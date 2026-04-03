"""Brand kit management: templates and autofill for Rusvel designs."""
from __future__ import annotations

import time

import httpx

from rusvel.db.database import BrandTemplateDB, get_session, init_db
from rusvel.tools.canva import CANVA_API_BASE, _headers, get_access_token


# --- Brand Templates from Canva ---

def list_brand_templates() -> list[dict]:
    """List all brand templates available in the Canva account."""
    resp = httpx.get(
        f"{CANVA_API_BASE}/brand-templates",
        headers=_headers(),
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    return data.get("items", [])


def get_template_dataset(brand_template_id: str) -> dict:
    """Get the autofill dataset (available fields) for a brand template.

    Returns the fields that can be filled programmatically (text, image, chart).
    """
    resp = httpx.get(
        f"{CANVA_API_BASE}/brand-templates/{brand_template_id}/dataset",
        headers=_headers(),
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def autofill_template(
    brand_template_id: str,
    data: dict,
    title: str = "Rusvel Post",
) -> dict:
    """Create a new design by autofilling a brand template.

    Args:
        brand_template_id: The Canva brand template ID
        data: Dict of field replacements. Format:
            {
                "field_name": {"type": "text", "text": "value"},
                "image_field": {"type": "image", "asset_id": "canva_asset_id"},
            }
        title: Title for the new design

    Returns:
        Design data with edit_url and view_url
    """
    body = {
        "brand_template_id": brand_template_id,
        "data": data,
        "title": title[:255],
    }

    resp = httpx.post(
        f"{CANVA_API_BASE}/autofills",
        headers=_headers(),
        json=body,
        timeout=30,
    )
    resp.raise_for_status()
    result = resp.json()

    # Poll for completion
    job = result.get("job", {})
    job_id = job.get("id")
    while job.get("status") == "in_progress" and job_id:
        time.sleep(2)
        poll_resp = httpx.get(
            f"{CANVA_API_BASE}/autofills/{job_id}",
            headers=_headers(),
            timeout=15,
        )
        poll_resp.raise_for_status()
        result = poll_resp.json()
        job = result.get("job", {})

    if job.get("status") == "failed":
        raise RuntimeError(f"Autofill failed: {job.get('error', {})}")

    return job.get("result", result)


# --- Local Template Registry ---

def register_template(
    name: str,
    design_type: str,
    canva_template_id: str,
    description: str = "",
) -> BrandTemplateDB:
    """Register a Canva brand template for use by the agents.

    Args:
        name: Friendly name (e.g., "Post Food Porn")
        design_type: One of: instagram_feed, instagram_story, instagram_reel, instagram_carousel
        canva_template_id: The Canva brand template ID
        description: What this template is for
    """
    init_db()
    session = get_session()
    try:
        template = BrandTemplateDB(
            name=name,
            design_type=design_type,
            canva_design_id=canva_template_id,
            description=description,
        )
        session.add(template)
        session.commit()
        # Capture values before closing session
        template_id = template.id
        session.close()

        # Return a detached-safe object info
        class _Result:
            pass
        result = _Result()
        result.id = template_id
        result.name = name
        result.design_type = design_type
        result.canva_design_id = canva_template_id
        return result
    except Exception:
        session.close()
        raise


def get_templates_for_type(design_type: str) -> list[BrandTemplateDB]:
    """Get registered templates for a specific design type."""
    init_db()
    session = get_session()
    try:
        return (
            session.query(BrandTemplateDB)
            .filter(BrandTemplateDB.design_type == design_type)
            .all()
        )
    finally:
        session.close()


def get_all_templates() -> list[BrandTemplateDB]:
    """Get all registered templates."""
    init_db()
    session = get_session()
    try:
        return session.query(BrandTemplateDB).all()
    finally:
        session.close()


def create_design_from_template(
    template_id: int,
    text_fields: dict[str, str],
    image_asset_id: str | None = None,
    image_field_name: str | None = None,
    title: str = "Rusvel Post",
) -> dict:
    """Create a design by autofilling a registered template.

    Args:
        template_id: Local template DB ID
        text_fields: Dict of {field_name: text_value}
        image_asset_id: Canva asset ID for the image field
        image_field_name: Name of the image field in the template
        title: Design title

    Returns:
        Design data with URLs
    """
    init_db()
    session = get_session()
    try:
        template = session.get(BrandTemplateDB, template_id)
        if not template:
            raise ValueError(f"Template #{template_id} not found")

        canva_template_id = template.canva_design_id
    finally:
        session.close()

    # Build autofill data
    data = {}
    for field_name, text_value in text_fields.items():
        data[field_name] = {"type": "text", "text": text_value}

    if image_asset_id and image_field_name:
        data[image_field_name] = {"type": "image", "asset_id": image_asset_id}

    return autofill_template(canva_template_id, data, title)


def create_design_for_post_with_template(post_id: int, template_id: int | None = None) -> dict:
    """Create a Canva design for a content post using a brand template.

    If no template_id is provided, picks the best matching template based on
    the post's platform and type.

    Args:
        post_id: Content post ID
        template_id: Optional specific template to use

    Returns:
        Design data with URLs
    """
    from rusvel.db.repositories import ContentRepository
    from rusvel.tools.media_library import MediaLibrary

    content_repo = ContentRepository()
    try:
        post = content_repo.get_by_id(post_id)
        if not post:
            raise ValueError(f"Post #{post_id} not found")

        # Determine design type
        platform = post.platform.value
        post_type = post.post_type.value
        if post_type in ("reel", "story"):
            design_type = f"instagram_{post_type}"
        elif post_type == "carousel":
            design_type = "instagram_carousel"
        else:
            design_type = "instagram_feed"

        # Find template
        if template_id:
            init_db()
            session = get_session()
            template = session.get(BrandTemplateDB, template_id)
            session.close()
            if not template:
                raise ValueError(f"Template #{template_id} not found")
        else:
            templates = get_templates_for_type(design_type)
            if not templates:
                raise ValueError(
                    f"No templates registered for '{design_type}'. "
                    f"Create a brand template in Canva and register it with: "
                    f"rusvel canva register-template"
                )
            template = templates[0]

        # Get template dataset to know field names
        dataset = get_template_dataset(template.canva_design_id)
        fields = dataset.get("dataset", {})

        # Build autofill data matching available fields
        data = {}
        for field_name, field_info in fields.items():
            field_type = field_info.get("type", "")
            if field_type == "text":
                name_lower = field_name.lower()
                if any(kw in name_lower for kw in ["caption", "texto", "text", "body", "descripcion"]):
                    data[field_name] = {"type": "text", "text": post.design_caption or ""}
                elif any(kw in name_lower for kw in ["hashtag", "hash", "tag"]):
                    data[field_name] = {"type": "text", "text": post.hashtags.to_string() if (post.hashtags.primary or post.hashtags.secondary) else ""}
                elif any(kw in name_lower for kw in ["titulo", "title", "hook"]):
                    data[field_name] = {"type": "text", "text": post.title or ""}
                elif any(kw in name_lower for kw in ["cta", "call", "accion"]):
                    data[field_name] = {"type": "text", "text": post.cta or ""}
                else:
                    data[field_name] = {"type": "text", "text": ""}

            elif field_type == "image":
                # Try to find a matching image from media library
                media_lib = MediaLibrary()
                try:
                    # Search by relevant category
                    caption_lower = post.caption.lower()
                    if "panch" in caption_lower or "food" in caption_lower:
                        category = "panchos"
                    elif "panchup" in caption_lower or "standup" in caption_lower or "stand up" in caption_lower:
                        category = "panchup"
                    elif "vegan" in caption_lower or "plant" in caption_lower:
                        category = "panchos"
                    elif "trago" in caption_lower or "vino" in caption_lower or "limonada" in caption_lower:
                        category = "bebidas"
                    else:
                        category = "local"

                    assets = media_lib.get_by_category(category)
                    # Pick one that's uploaded to Canva
                    uploaded = [a for a in assets if a.uploaded_to_canva and a.canva_asset_id]
                    if uploaded:
                        data[field_name] = {"type": "image", "asset_id": uploaded[0].canva_asset_id}
                finally:
                    media_lib.close()

        title = f"Rusvel - {post.caption[:40]}..."
        return autofill_template(template.canva_design_id, data, title)

    finally:
        content_repo.close()
