from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from typing import List

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from rusvel.db.database import ContentPostDB, get_session, init_db
from rusvel.db.repositories import ContentRepository
from rusvel.models.content import ContentStatus
from rusvel.tools.calendar_tools import CalendarRepository
from rusvel.tools.instagram import get_recent_media
from rusvel.tools.meta_ads import boost_post, get_campaigns as get_meta_campaigns

TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Dashboard principal con resumen."""
    repo = ContentRepository()
    try:
        all_posts = repo.get_all()
        stats = {
            "total": len(all_posts),
            "draft": len([p for p in all_posts if p.status == ContentStatus.DRAFT]),
            "pending": len([p for p in all_posts if p.status == ContentStatus.PENDING_APPROVAL]),
            "approved": len([p for p in all_posts if p.status == ContentStatus.APPROVED]),
            "published": len([p for p in all_posts if p.status == ContentStatus.PUBLISHED]),
            "rejected": len([p for p in all_posts if p.status == ContentStatus.REJECTED]),
        }
        recent = all_posts[:5]
        return templates.TemplateResponse("dashboard.html", {
            "request": request,
            "stats": stats,
            "recent": recent,
        })
    finally:
        repo.close()


@router.get("/queue", response_class=HTMLResponse)
async def approval_queue(request: Request):
    """Cola de posts pendientes de aprobación."""
    repo = ContentRepository()
    try:
        pending = repo.get_by_status(ContentStatus.PENDING_APPROVAL)
        drafts = repo.get_by_status(ContentStatus.DRAFT)
        return templates.TemplateResponse("queue.html", {
            "request": request,
            "pending": pending,
            "drafts": drafts,
        })
    finally:
        repo.close()


@router.get("/review/{post_id}", response_class=HTMLResponse)
async def review_post(request: Request, post_id: int):
    """Vista de review de un post individual."""
    from rusvel.db.database import MediaAssetDB, get_session as get_db_session
    repo = ContentRepository()
    try:
        post = repo.get_by_id(post_id)
        if not post:
            return templates.TemplateResponse("error.html", {
                "request": request,
                "message": f"Post #{post_id} no encontrado.",
            })
        session = get_db_session()
        media_assets = session.query(MediaAssetDB).filter(
            MediaAssetDB.public_url.isnot(None)
        ).order_by(MediaAssetDB.category, MediaAssetDB.filename).all()
        session.close()
        return templates.TemplateResponse("review.html", {
            "request": request,
            "post": post,
            "media_assets": media_assets,
        })
    finally:
        repo.close()


@router.post("/review/{post_id}/approve")
async def approve_post(post_id: int, notes: str = Form(default="")):
    """Aprobar un post."""
    repo = ContentRepository()
    try:
        repo.update_status(post_id, ContentStatus.APPROVED, notes or None)
    finally:
        repo.close()
    return RedirectResponse(url="/queue", status_code=303)


@router.post("/review/{post_id}/reject")
async def reject_post(post_id: int, notes: str = Form(default="")):
    """Rechazar un post."""
    repo = ContentRepository()
    try:
        repo.update_status(post_id, ContentStatus.REJECTED, notes or None)
    finally:
        repo.close()
    return RedirectResponse(url="/queue", status_code=303)


@router.post("/review/{post_id}/submit")
async def submit_for_approval(post_id: int):
    """Enviar un draft a aprobación."""
    repo = ContentRepository()
    try:
        repo.update_status(post_id, ContentStatus.PENDING_APPROVAL)
    finally:
        repo.close()
    return RedirectResponse(url="/queue", status_code=303)


@router.post("/review/{post_id}/regenerate-design")
async def regenerate_design(post_id: int):
    """Regenerate Canva design for a post using brand templates."""
    try:
        from rusvel.tools.brand_kit import create_design_for_post_with_template
        from rusvel.db.database import ContentPostDB, get_session as get_db_session

        result = create_design_for_post_with_template(post_id)
        design = result.get("design", result)
        urls = design.get("urls", {})

        session = get_db_session()
        db_post = session.get(ContentPostDB, post_id)
        if db_post:
            db_post.canva_edit_url = urls.get("edit_url", "")
            db_post.canva_view_url = urls.get("view_url", "")
            db_post.canva_design_id = design.get("id", "")
            session.commit()
        session.close()
    except Exception:
        pass
    return RedirectResponse(url=f"/review/{post_id}", status_code=303)


@router.get("/calendar", response_class=HTMLResponse)
async def calendar_view(request: Request, week_offset: int = Query(default=0)):
    """Vista de calendario semanal."""
    cal_repo = CalendarRepository()
    content_repo = ContentRepository()
    try:
        today = datetime.now().date()
        start_of_week = today - timedelta(days=today.weekday()) + timedelta(weeks=week_offset)

        days = []
        for i in range(7):
            day_date = start_of_week + timedelta(days=i)
            day_start = datetime.combine(day_date, datetime.min.time())
            day_end = datetime.combine(day_date, datetime.max.time())
            entries = cal_repo.get_by_date_range(day_start, day_end)

            day_posts = []
            for entry in entries:
                post = content_repo.get_by_id(entry.content_post_id)
                day_posts.append({"entry": entry, "post": post})

            days.append({
                "date": day_date,
                "day_name": ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"][i],
                "is_today": day_date == today,
                "posts": day_posts,
            })

        return templates.TemplateResponse("calendar.html", {
            "request": request,
            "days": days,
            "week_offset": week_offset,
            "week_start": start_of_week,
            "week_end": start_of_week + timedelta(days=6),
        })
    finally:
        cal_repo.close()
        content_repo.close()


@router.get("/posts", response_class=HTMLResponse)
async def all_posts(request: Request, status: str = Query(default="all")):
    """Lista de todos los posts."""
    repo = ContentRepository()
    try:
        if status == "all":
            posts = repo.get_all()
        else:
            posts = repo.get_by_status(ContentStatus(status))
        return templates.TemplateResponse("posts.html", {
            "request": request,
            "posts": posts,
            "current_status": status,
        })
    finally:
        repo.close()


@router.post("/review/{post_id}/edit")
async def edit_post(
    request: Request,
    post_id: int,
    title: str = Form(default=""),
    caption: str = Form(default=""),
    design_caption: str = Form(default=""),
    cta: str = Form(default=""),
    hashtags_primary: str = Form(default=""),
    hashtags_secondary: str = Form(default=""),
    media_asset_id: str = Form(default=""),
    media_url: str = Form(default=""),
    post_type: str = Form(default="feed"),
):
    """Editar los campos de un post."""
    from rusvel.db.database import MediaAssetDB

    session = get_session()
    try:
        db_post = session.query(ContentPostDB).filter(ContentPostDB.id == post_id).first()
        if db_post:
            db_post.title = title or None
            db_post.caption = caption
            db_post.design_caption = design_caption or None
            db_post.cta = cta or None
            db_post.hashtags_json = {
                "primary": [h.strip() for h in hashtags_primary.split(",") if h.strip()],
                "secondary": [h.strip() for h in hashtags_secondary.split(",") if h.strip()],
            }
            # Media: prefer asset selection, fallback to manual URL
            if media_asset_id:
                asset = session.get(MediaAssetDB, int(media_asset_id))
                if asset and asset.public_url:
                    db_post.media_urls_json = [asset.public_url]
            elif media_url:
                db_post.media_urls_json = [media_url]
            db_post.post_type = post_type
            session.commit()
    finally:
        session.close()

    # Check if regenerate was requested
    regenerate = request.query_params.get("regenerate")
    if regenerate:
        try:
            from rusvel.tools.brand_kit import create_design_for_post_with_template
            result = create_design_for_post_with_template(post_id)
            design = result.get("design", result)
            urls = design.get("urls", {})
            session = get_session()
            db_post = session.get(ContentPostDB, post_id)
            if db_post:
                db_post.canva_edit_url = urls.get("edit_url", "")
                db_post.canva_view_url = urls.get("view_url", "")
                db_post.canva_design_id = design.get("id", "")
                session.commit()
            session.close()
        except Exception:
            pass

    return RedirectResponse(url=f"/review/{post_id}", status_code=303)


@router.get("/campaigns", response_class=HTMLResponse)
async def campaigns_view(request: Request):
    """Listar campañas de Meta Ads y mostrar formulario de creación."""
    repo = ContentRepository()
    try:
        campaigns = get_meta_campaigns()
        published_posts = repo.get_by_status(ContentStatus.PUBLISHED)
        return templates.TemplateResponse("campaigns.html", {
            "request": request,
            "campaigns": campaigns,
            "published_posts": published_posts,
            "msg": request.query_params.get("msg"),
            "error": request.query_params.get("error"),
        })
    finally:
        repo.close()


@router.post("/campaigns/create")
async def create_campaign(
    post_id: int = Form(...),
    objective: str = Form(default="awareness"),
    daily_budget: int = Form(default=500),
    days: int = Form(default=7),
    placements: List[str] = Form(default=[]),
    age_min: int = Form(default=18),
    age_max: int = Form(default=65),
    countries: str = Form(default="AR"),
    cta_type: str = Form(default="LEARN_MORE"),
):
    """Crear una campaña de boost en Meta Ads."""
    repo = ContentRepository()
    try:
        post = repo.get_by_id(post_id)
        if not post:
            return RedirectResponse(
                url="/campaigns?error=Post+no+encontrado", status_code=303,
            )

        # Find matching IG media by caption
        recent_media = get_recent_media(limit=25)
        ig_media_id = None
        for media in recent_media:
            if media.get("caption", "").strip() == post.caption.strip():
                ig_media_id = media["id"]
                break

        if not ig_media_id:
            return RedirectResponse(
                url="/campaigns?error=No+se+encontró+el+media+en+Instagram",
                status_code=303,
            )

        country_list = [c.strip() for c in countries.split(",") if c.strip()]

        boost_post(
            ig_media_id=ig_media_id,
            objective=objective,
            daily_budget=daily_budget,
            days=days,
            placements=placements,
            age_min=age_min,
            age_max=age_max,
            countries=country_list,
            cta_type=cta_type,
        )

        return RedirectResponse(url="/campaigns?msg=success", status_code=303)
    except Exception as e:
        return RedirectResponse(
            url=f"/campaigns?error={str(e)}", status_code=303,
        )
    finally:
        repo.close()
