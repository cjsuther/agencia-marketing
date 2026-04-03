from __future__ import annotations

import json

import anthropic

from rusvel.config import ANTHROPIC_API_KEY, CLAUDE_MODEL, load_prompt
from rusvel.db.database import init_db
from rusvel.db.repositories import ContentRepository
from rusvel.models.content import ContentPost, ContentStatus, HashtagSet, Platform, PostType, ReelScript


def _build_system_prompt() -> str:
    brand_guide = load_prompt("brand_guide.md")
    creator_prompt = load_prompt("content_creator.md")
    return f"{creator_prompt}\n\n---\n\n## Guía de Marca Completa\n\n{brand_guide}"


def _parse_content_posts(response_text: str) -> list[ContentPost]:
    """Parse the agent's JSON response into ContentPost models."""
    # Try to extract JSON from the response
    posts = []

    # Look for JSON arrays or objects in the response
    text = response_text.strip()

    # Try to find JSON blocks (between ```json and ```, or raw JSON)
    json_blocks = []

    if "```json" in text:
        parts = text.split("```json")
        for part in parts[1:]:
            json_str = part.split("```")[0].strip()
            json_blocks.append(json_str)
    elif "```" in text:
        parts = text.split("```")
        for i, part in enumerate(parts):
            if i % 2 == 1:  # odd indices are code blocks
                json_blocks.append(part.strip())
    else:
        json_blocks.append(text)

    for block in json_blocks:
        try:
            data = json.loads(block)
            if isinstance(data, list):
                for item in data:
                    posts.append(_dict_to_post(item))
            elif isinstance(data, dict):
                posts.append(_dict_to_post(data))
        except json.JSONDecodeError:
            # Try to find individual JSON objects
            depth = 0
            start = None
            for i, ch in enumerate(block):
                if ch == "{":
                    if depth == 0:
                        start = i
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0 and start is not None:
                        try:
                            obj = json.loads(block[start : i + 1])
                            posts.append(_dict_to_post(obj))
                        except json.JSONDecodeError:
                            pass
                        start = None

    return posts


def _dict_to_post(data: dict) -> ContentPost:
    """Convert a dict from the agent's response to a ContentPost."""
    hashtags_data = data.get("hashtags", {})
    hashtags = HashtagSet(
        primary=hashtags_data.get("primary", []),
        secondary=hashtags_data.get("secondary", []),
    )

    reel_script = None
    if data.get("reel_script"):
        rs = data["reel_script"]
        reel_script = ReelScript(
            hook=rs.get("hook", ""),
            body=rs.get("body", []),
            cta=rs.get("cta", ""),
            duration_seconds=rs.get("duration_seconds", 30),
            audio_suggestion=rs.get("audio_suggestion"),
        )

    caption = data.get("caption", "")
    title = data.get("title") or data.get("titulo") or caption.split("\n")[0][:100]
    cta_text = data.get("cta") or data.get("call_to_action") or ""

    return ContentPost(
        platform=Platform(data.get("platform", "instagram")),
        post_type=PostType(data.get("post_type", "feed")),
        caption=caption,
        title=title,
        cta=cta_text,
        hashtags=hashtags,
        reel_script=reel_script,
        status=ContentStatus.DRAFT,
    )


def generate_content(prompt: str, save: bool = True) -> list[ContentPost]:
    """Generate content using the Content Creator agent.

    Args:
        prompt: The user's request (e.g. "Generá 3 ideas de posts para esta semana")
        save: Whether to save generated posts to the database

    Returns:
        List of generated ContentPost objects
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    system_prompt = _build_system_prompt()

    message = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=4096,
        system=system_prompt,
        messages=[{"role": "user", "content": prompt}],
    )

    response_text = message.content[0].text
    posts = _parse_content_posts(response_text)

    if save and posts:
        init_db()
        repo = ContentRepository()
        try:
            from rusvel.tools.media_library import MediaLibrary
            lib = MediaLibrary()
            for post in posts:
                if not post.media_urls:
                    url = lib.pick_image_for_post(post.caption)
                    if url:
                        post.media_urls = [url]
                repo.save(post)
                # Auto-generate Canva design using brand template
                _create_canva_design(post, repo)
            lib.close()
        finally:
            repo.close()

    return posts, response_text


def _create_canva_design(post: ContentPost, repo: ContentRepository) -> None:
    """Try to create a Canva design for a post using brand templates.

    Best-effort: if it fails (no templates, Canva auth expired, etc.), the post
    is saved without a design and can be created later.
    """
    try:
        from rusvel.tools.brand_kit import create_design_for_post_with_template
        from rusvel.db.database import get_session, ContentPostDB

        result = create_design_for_post_with_template(post.id)

        # Extract URLs from the result
        design = result.get("design", result)
        urls = design.get("urls", {})
        design_id = design.get("id", "")
        edit_url = urls.get("edit_url", "")
        view_url = urls.get("view_url", "")

        if edit_url or view_url:
            session = get_session()
            db_post = session.get(ContentPostDB, post.id)
            if db_post:
                db_post.canva_edit_url = edit_url
                db_post.canva_view_url = view_url
                db_post.canva_design_id = design_id
                session.commit()
            session.close()
            post.canva_edit_url = edit_url
            post.canva_view_url = view_url
            post.canva_design_id = design_id
    except Exception:
        pass  # Best-effort, don't fail the post creation


def generate_weekly_plan(theme: str | None = None) -> tuple[list[ContentPost], str]:
    """Generate a full week's content plan.

    Args:
        theme: Optional theme or focus for the week

    Returns:
        Tuple of (list of ContentPost, raw response text)
    """
    base_prompt = (
        "Generá un plan de contenido para la semana completa (lunes a domingo) "
        "para Rusvel. Incluí al menos 1 post por día, mezclando entre feed, "
        "reels y stories para Instagram. "
        "Recordá que los miércoles hay Panchup (standup comedy). "
        "Devolvé cada pieza de contenido en formato JSON."
    )

    if theme:
        base_prompt += f"\n\nTema o foco de la semana: {theme}"

    return generate_content(base_prompt)
