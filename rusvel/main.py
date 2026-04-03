from __future__ import annotations

import json

import click

from rusvel.db.database import init_db
from rusvel.db.repositories import ContentRepository
from rusvel.models.content import ContentStatus


@click.group()
def cli():
    """Rusvel Marketing Agency - CLI"""
    init_db()


@cli.command()
@click.argument("prompt")
def generate(prompt: str):
    """Generar contenido con el Content Creator Agent.

    Ejemplo: rusvel generate "Generá 3 ideas de posts para esta semana"
    """
    from rusvel.agents.content_creator import generate_content

    click.echo("Generando contenido...\n")
    posts, raw = generate_content(prompt)

    if not posts:
        click.echo("No se pudieron parsear posts estructurados.")
        click.echo("\nRespuesta del agente:\n")
        click.echo(raw)
        return

    click.echo(f"Se generaron {len(posts)} piezas de contenido:\n")
    for i, post in enumerate(posts, 1):
        click.echo(f"--- Post #{i} (ID: {post.id}) ---")
        click.echo(f"Plataforma: {post.platform.value}")
        click.echo(f"Tipo: {post.post_type.value}")
        click.echo(f"Caption: {post.caption[:100]}...")
        click.echo(f"Hashtags: {post.hashtags.to_string()[:80]}...")
        if post.reel_script:
            click.echo(f"Hook: {post.reel_script.hook}")
        if post.canva_edit_url:
            click.echo(f"Canva: {post.canva_edit_url}")
        click.echo()


@cli.command()
@click.option("--theme", "-t", default=None, help="Tema o foco de la semana")
def weekly(theme: str | None):
    """Generar plan semanal de contenido.

    Ejemplo: rusvel weekly -t "Semana de lanzamiento wraps"
    """
    from rusvel.agents.content_creator import generate_weekly_plan

    click.echo("Generando plan semanal...\n")
    posts, raw = generate_weekly_plan(theme)

    if not posts:
        click.echo("No se pudieron parsear posts estructurados.")
        click.echo("\nRespuesta del agente:\n")
        click.echo(raw)
        return

    click.echo(f"Plan semanal: {len(posts)} piezas de contenido generadas\n")
    for i, post in enumerate(posts, 1):
        click.echo(f"#{i} [{post.platform.value}/{post.post_type.value}] {post.caption[:80]}...")
        click.echo()


@cli.command()
@click.option("--status", "-s", default="all", help="Filtrar por status: draft, pending_approval, approved, rejected, published, all")
def list_posts(status: str):
    """Listar contenido generado."""
    repo = ContentRepository()
    try:
        if status == "all":
            posts = repo.get_all()
        else:
            posts = repo.get_by_status(ContentStatus(status))

        if not posts:
            click.echo("No hay posts.")
            return

        click.echo(f"Total: {len(posts)} posts\n")
        for post in posts:
            click.echo(f"[{post.id}] [{post.status.value}] [{post.platform.value}/{post.post_type.value}] {post.caption[:60]}...")
    finally:
        repo.close()


@cli.command()
@click.argument("post_id", type=int)
def view(post_id: int):
    """Ver detalle de un post por ID."""
    repo = ContentRepository()
    try:
        post = repo.get_by_id(post_id)
        if not post:
            click.echo(f"Post {post_id} no encontrado.")
            return

        click.echo(f"=== Post #{post.id} ===")
        click.echo(f"Status: {post.status.value}")
        click.echo(f"Plataforma: {post.platform.value}")
        click.echo(f"Tipo: {post.post_type.value}")
        click.echo(f"Creado: {post.created_at}")
        click.echo(f"\nCaption:\n{post.caption}")
        click.echo(f"\nHashtags:\n{post.hashtags.to_string()}")
        if post.reel_script:
            click.echo(f"\n--- Reel Script ---")
            click.echo(f"Hook: {post.reel_script.hook}")
            for j, seg in enumerate(post.reel_script.body, 1):
                click.echo(f"Segmento {j}: {seg}")
            click.echo(f"CTA: {post.reel_script.cta}")
            click.echo(f"Duración: {post.reel_script.duration_seconds}s")
            if post.reel_script.audio_suggestion:
                click.echo(f"Audio: {post.reel_script.audio_suggestion}")
        if post.media_urls:
            click.echo(f"\nImagen: {post.media_urls[0]}")
        if post.reviewer_notes:
            click.echo(f"\nNotas del reviewer: {post.reviewer_notes}")
    finally:
        repo.close()


@cli.command()
@click.argument("post_id", type=int)
@click.option("--notes", "-n", default=None, help="Notas opcionales")
def approve(post_id: int, notes: str | None):
    """Aprobar un post para publicación."""
    repo = ContentRepository()
    try:
        success = repo.update_status(post_id, ContentStatus.APPROVED, notes)
        if success:
            click.echo(f"Post #{post_id} aprobado.")
        else:
            click.echo(f"Post {post_id} no encontrado.")
    finally:
        repo.close()


@cli.command()
@click.argument("post_id", type=int)
@click.option("--notes", "-n", required=True, help="Razón del rechazo")
def reject(post_id: int, notes: str):
    """Rechazar un post."""
    repo = ContentRepository()
    try:
        success = repo.update_status(post_id, ContentStatus.REJECTED, notes)
        if success:
            click.echo(f"Post #{post_id} rechazado.")
        else:
            click.echo(f"Post {post_id} no encontrado.")
    finally:
        repo.close()


@cli.command()
def schedule():
    """Programar posts aprobados en el calendario."""
    from rusvel.agents.scheduler import schedule_approved_content

    click.echo("Programando contenido aprobado...\n")
    results = schedule_approved_content()

    if not results:
        click.echo("No hay posts aprobados para programar.")
        return

    for r in results:
        if "error" in r:
            click.echo(f"  Error post #{r['post_id']}: {r['error']}")
        else:
            click.echo(f"  Post #{r['post_id']} -> {r['scheduled']} ({r['platform']})")
            if r.get("rationale"):
                click.echo(f"    Razon: {r['rationale']}")

    click.echo(f"\n{len([r for r in results if 'error' not in r])} posts programados.")


@cli.command()
def publish():
    """Publicar contenido programado que ya esta listo."""
    from rusvel.workflows.daily_publish import run_daily_publish

    click.echo("Verificando contenido listo para publicar...\n")
    results = run_daily_publish()

    if not results:
        click.echo("No hay contenido listo para publicar.")
        return

    for r in results:
        status = r["status"]
        post_id = r["post_id"]
        if status == "published":
            click.echo(f"  Post #{post_id} publicado en {r.get('platform', '?')}")
        elif status == "skipped":
            click.echo(f"  Post #{post_id} omitido: {r.get('reason', '?')}")
        elif status == "failed":
            click.echo(f"  Post #{post_id} fallo: {r.get('error', '?')}")

    published = [r for r in results if r["status"] == "published"]
    click.echo(f"\n{len(published)} posts publicados.")


@cli.group()
def ig():
    """Comandos de Instagram."""
    pass


@ig.command("info")
def ig_info():
    """Ver info de la cuenta de Instagram."""
    from rusvel.tools.instagram import get_account_info
    try:
        info = get_account_info()
        click.echo(f"Cuenta: @{info.get('username', '?')}")
        click.echo(f"Seguidores: {info.get('followers_count', 0)}")
        click.echo(f"Siguiendo: {info.get('follows_count', 0)}")
        click.echo(f"Posts: {info.get('media_count', 0)}")
        click.echo(f"Bio: {info.get('biography', '')}")
    except Exception as e:
        click.echo(f"Error: {e}")


@ig.command("recent")
@click.option("--limit", "-l", default=5, help="Cantidad de posts")
def ig_recent(limit: int):
    """Ver posts recientes de Instagram."""
    from rusvel.tools.instagram import get_recent_media
    try:
        posts = get_recent_media(limit)
        for p in posts:
            caption = (p.get("caption", "") or "")[:60]
            click.echo(f"  [{p.get('media_type', '?')}] {caption}... | Likes: {p.get('like_count', 0)}")
    except Exception as e:
        click.echo(f"Error: {e}")


@ig.command("insights")
def ig_insights():
    """Ver insights de la cuenta de Instagram."""
    from rusvel.tools.instagram import get_account_insights
    try:
        data = get_account_insights()
        for key, val in data.items():
            click.echo(f"  {key}: {val}")
    except Exception as e:
        click.echo(f"Error: {e}")


@ig.group("token")
def ig_token():
    """Gestionar el token de Meta/Instagram."""
    pass


@ig_token.command("status")
def ig_token_status():
    """Ver estado del token actual."""
    from rusvel.tools.meta_auth import token_status
    status = token_status()
    for key, val in status.items():
        click.echo(f"  {key}: {val}")


@ig_token.command("exchange")
def ig_token_exchange():
    """Intercambiar token short-lived por long-lived (~60 dias)."""
    from rusvel.tools.meta_auth import exchange_token
    try:
        result = exchange_token()
        expires_days = result.get("expires_in", 0) / 86400
        click.echo(f"Token long-lived obtenido!")
        click.echo(f"Expira en: {expires_days:.0f} dias")
        click.echo(f"Guardado en: data/meta_token.json")
    except Exception as e:
        click.echo(f"Error: {e}")


@ig_token.command("refresh")
def ig_token_refresh():
    """Refrescar el token long-lived manualmente."""
    from rusvel.tools.meta_auth import refresh_token
    try:
        result = refresh_token()
        expires_days = result.get("expires_in", 0) / 86400
        click.echo(f"Token refrescado!")
        click.echo(f"Expira en: {expires_days:.0f} dias")
    except Exception as e:
        click.echo(f"Error: {e}")


@ig.group("ads")
def ig_ads():
    """Gestionar anuncios de Instagram via Meta Ads."""
    pass


@ig_ads.command("campaigns")
def ig_ads_campaigns():
    """Listar campanas publicitarias."""
    from rusvel.tools.meta_ads import get_campaigns
    try:
        campaigns = get_campaigns()
        if not campaigns:
            click.echo("No hay campanas.")
            return
        for c in campaigns:
            click.echo(f"  [{c['id']}] [{c.get('status','?')}] {c.get('name','?')} - Objetivo: {c.get('objective','?')}")
    except Exception as e:
        click.echo(f"Error: {e}")


@ig_ads.command("boost")
@click.argument("post_id", type=int)
@click.option("--budget", "-b", type=int, required=True, help="Presupuesto diario en centavos (ej: 50000 = $5 USD)")
@click.option("--days", "-d", default=7, help="Duracion en dias")
@click.option("--objective", "-o", type=click.Choice(["awareness", "traffic", "engagement"]), default="engagement")
def ig_ads_boost(post_id: int, budget: int, days: int, objective: str):
    """Impulsar un post existente como anuncio.

    Ejemplo: rusvel ig ads boost 10 -b 50000 -d 7 -o engagement
    Se crea en estado PAUSED para revision.
    """
    from rusvel.tools.meta_ads import boost_post
    from rusvel.tools.instagram import get_recent_media

    # Find the IG media ID from the post
    from rusvel.db.database import init_db, get_session, ContentPostDB
    init_db()
    session = get_session()
    try:
        db_post = session.get(ContentPostDB, post_id)
        if not db_post:
            click.echo(f"Post #{post_id} no encontrado.")
            return

        # Look for the IG media ID by matching caption start
        ig_media_id = None
        recent = get_recent_media(limit=25)
        post_caption_start = (db_post.caption or "")[:40]
        for m in recent:
            caption = (m.get("caption", "") or "")
            if post_caption_start and caption.startswith(post_caption_start):
                ig_media_id = m["id"]
                break

        if not ig_media_id:
            click.echo(f"No se encontro el post #{post_id} en Instagram.")
            click.echo("Asegurate de que el post fue publicado primero.")
            return

        click.echo(f"Impulsando post #{post_id} (IG: {ig_media_id})...")
        click.echo(f"  Presupuesto: {budget} centavos/dia x {days} dias")
        click.echo(f"  Objetivo: {objective}")
        click.echo(f"  Estado: PAUSED (revisalo en Meta Ads Manager)")
        click.echo()

        result = boost_post(
            ig_media_id=ig_media_id,
            daily_budget=budget,
            days=days,
            objective=objective,
        )

        click.echo(f"Anuncio creado!")
        click.echo(f"  Campaign: {result['campaign_id']}")
        click.echo(f"  Ad Set:   {result['adset_id']}")
        click.echo(f"  Creative: {result['creative_id']}")
        click.echo(f"  Ad:       {result['ad_id']}")
        click.echo(f"\nActiva la campana en Meta Ads Manager o con:")
        click.echo(f"  rusvel ig ads activate {result['campaign_id']}")

    except Exception as e:
        click.echo(f"Error: {e}")
    finally:
        session.close()


@ig_ads.command("insights")
@click.argument("campaign_id")
@click.option("--period", "-p", default="last_7d", help="last_7d, last_14d, last_30d")
def ig_ads_insights(campaign_id: str, period: str):
    """Ver metricas de una campana publicitaria."""
    from rusvel.tools.meta_ads import get_campaign_insights
    try:
        data = get_campaign_insights(campaign_id, date_preset=period)
        if not data:
            click.echo("Sin datos para este periodo.")
            return
        for row in data:
            click.echo(f"  Impresiones: {row.get('impressions', 0)}")
            click.echo(f"  Alcance: {row.get('reach', 0)}")
            click.echo(f"  Gasto: ${row.get('spend', '0')}")
            click.echo(f"  CPM: ${row.get('cpm', '0')}")
            click.echo(f"  CPC: ${row.get('cpc', '0')}")
            click.echo(f"  CTR: {row.get('ctr', '0')}%")
            click.echo(f"  Clicks: {row.get('clicks', 0)}")
            actions = row.get("actions", [])
            if actions:
                click.echo(f"  Acciones:")
                for a in actions:
                    click.echo(f"    {a.get('action_type', '?')}: {a.get('value', 0)}")
    except Exception as e:
        click.echo(f"Error: {e}")


@ig_ads.command("account")
@click.option("--period", "-p", default="last_30d", help="last_7d, last_14d, last_30d")
def ig_ads_account(period: str):
    """Ver metricas generales de la cuenta publicitaria."""
    from rusvel.tools.meta_ads import get_account_ad_insights
    try:
        data = get_account_ad_insights(date_preset=period)
        if not data:
            click.echo("Sin datos para este periodo.")
            return
        for row in data:
            click.echo(f"  Impresiones: {row.get('impressions', 0)}")
            click.echo(f"  Alcance: {row.get('reach', 0)}")
            click.echo(f"  Gasto: ${row.get('spend', '0')}")
            click.echo(f"  CPM: ${row.get('cpm', '0')}")
            click.echo(f"  CTR: {row.get('ctr', '0')}%")
    except Exception as e:
        click.echo(f"Error: {e}")


@ig_ads.command("activate")
@click.argument("object_id")
def ig_ads_activate(object_id: str):
    """Activar una campana, ad set o ad."""
    from rusvel.tools.meta_ads import update_status
    try:
        update_status(object_id, "ACTIVE")
        click.echo(f"Activado: {object_id}")
    except Exception as e:
        click.echo(f"Error: {e}")


@ig_ads.command("pause")
@click.argument("object_id")
def ig_ads_pause(object_id: str):
    """Pausar una campana, ad set o ad."""
    from rusvel.tools.meta_ads import update_status
    try:
        update_status(object_id, "PAUSED")
        click.echo(f"Pausado: {object_id}")
    except Exception as e:
        click.echo(f"Error: {e}")


@cli.command()
@click.option("--period", "-p", type=click.Choice(["semanal", "mensual"]), default="semanal")
def report(period: str):
    """Generar reporte de analytics."""
    from rusvel.agents.analytics import generate_report
    days = 7 if period == "semanal" else 30
    click.echo(f"Generando reporte {period}...\n")
    text = generate_report(period_days=days, report_type=period)
    click.echo(text)


@cli.command()
@click.argument("post_id", type=int)
def analyze(post_id: int):
    """Analizar el rendimiento de un post."""
    from rusvel.agents.analytics import analyze_post
    click.echo(f"Analizando post #{post_id}...\n")
    text = analyze_post(post_id)
    click.echo(text)


@cli.command()
@click.option("--theme", "-t", default=None, help="Tema o foco de la semana")
@click.option("--budget", "-b", type=float, default=None, help="Presupuesto semanal en ARS")
def strategy(theme: str | None, budget: float | None):
    """Generar estrategia semanal de contenido."""
    from rusvel.agents.strategist import plan_weekly_strategy
    click.echo("Generando estrategia...\n")
    text = plan_weekly_strategy(theme=theme, budget=budget)
    click.echo(text)


@cli.command()
@click.argument("name")
@click.argument("objective")
@click.option("--days", "-d", default=14, help="Duracion en dias")
@click.option("--budget", "-b", type=float, default=None, help="Presupuesto total en ARS")
def campaign(name: str, objective: str, days: int, budget: float | None):
    """Planificar una campana de marketing.

    Ejemplo: rusvel campaign "Lanzamiento Wraps" "Dar a conocer los nuevos wraps"
    """
    from rusvel.agents.strategist import plan_campaign
    click.echo(f"Planificando campana '{name}'...\n")
    text = plan_campaign(name, objective, days, budget)
    click.echo(text)


@cli.command()
def competition():
    """Analisis de competencia y recomendaciones."""
    from rusvel.agents.strategist import analyze_competition
    click.echo("Analizando competencia...\n")
    text = analyze_competition()
    click.echo(text)


@cli.command()
@click.argument("instruction")
def ask(instruction: str):
    """Hablar con el orchestrator (agente principal).

    Ejemplo: rusvel ask "Planificá la semana que viene con foco en Panchup"
    """
    from rusvel.agents.orchestrator import run
    click.echo("Procesando...\n")
    result = run(instruction)
    click.echo(result)


@cli.command("plan-week")
@click.option("--theme", "-t", default=None, help="Tema o foco de la semana")
@click.option("--budget", "-b", type=float, default=None, help="Presupuesto semanal en ARS")
def plan_week(theme: str | None, budget: float | None):
    """Planificar la semana completa (estrategia + contenido + aprobacion).

    Ejemplo: rusvel plan-week -t "Semana vegana" -b 5000
    """
    from rusvel.workflows.weekly_plan import run_weekly_plan
    click.echo("Planificando la semana completa...\n")
    result = run_weekly_plan(theme=theme, budget=budget)
    click.echo(result)


@cli.command("ads")
@click.option("--budget", "-b", type=float, default=None, help="Presupuesto mensual en ARS")
def ads(budget: float | None):
    """Obtener recomendaciones de pauta publicitaria."""
    from rusvel.agents.campaign_manager import get_ad_recommendations
    click.echo("Analizando recomendaciones de pauta...\n")
    text = get_ad_recommendations(budget)
    click.echo(text)


@cli.group()
def budget():
    """Comandos de presupuesto."""
    pass


@budget.command("summary")
def budget_summary():
    """Ver resumen de presupuesto y campanas."""
    from rusvel.tools.budget_tools import BudgetRepository
    repo = BudgetRepository()
    try:
        summary = repo.get_budget_summary()
        click.echo(f"Campanas activas: {summary['active_campaigns']}")
        click.echo(f"Presupuesto total: ${summary['total_budget_allocated']:,.0f}")
        click.echo(f"Gastado: ${summary['total_spent']:,.0f}")
        click.echo(f"Restante: ${summary['remaining']:,.0f}")
        click.echo(f"Gasto ultimos 7 dias: ${summary['spend_last_7_days']:,.0f}")
        click.echo(f"Gasto ultimos 30 dias: ${summary['spend_last_30_days']:,.0f}")
        if summary['campaigns']:
            click.echo(f"\nCampanas:")
            for c in summary['campaigns']:
                click.echo(f"  #{c['id']} [{c['status']}] {c['name']} - ${c['spent']:,.0f}/${c['budget']:,.0f} ({c['pct_used']}%)")
    finally:
        repo.close()


@budget.command("spend")
@click.argument("amount", type=float)
@click.argument("description")
@click.option("--campaign", "-c", type=int, default=None, help="ID de la campana")
def budget_spend(amount: float, description: str, campaign: int | None):
    """Registrar un gasto."""
    from rusvel.tools.budget_tools import BudgetRepository
    repo = BudgetRepository()
    try:
        repo.log_spend(amount, description, campaign)
        click.echo(f"Gasto registrado: ${amount:,.0f} - {description}")
    finally:
        repo.close()


@cli.command()
@click.option("--port", "-p", default=8000, help="Puerto del servidor")
def dashboard(port: int):
    """Iniciar el dashboard web."""
    import uvicorn
    click.echo(f"Iniciando dashboard en http://localhost:{port}")
    uvicorn.run("rusvel.web.app:app", host="0.0.0.0", port=port, reload=True)


@cli.group()
def canva():
    """Comandos de Canva."""
    pass


@canva.command("auth")
def canva_auth():
    """Autenticarse con Canva (abre el navegador)."""
    from rusvel.tools.canva import authenticate
    try:
        token = authenticate()
        click.echo(f"\nAutenticacion exitosa!")
        click.echo(f"Token guardado en data/canva_token.json")
        click.echo(f"Expira en: {token.get('expires_in', 0) // 3600} horas")
    except Exception as e:
        click.echo(f"Error: {e}")


@canva.command("profile")
def canva_profile():
    """Ver perfil de Canva autenticado."""
    from rusvel.tools.canva import get_profile
    try:
        profile = get_profile()
        click.echo(f"Perfil: {json.dumps(profile, indent=2, ensure_ascii=False)}")
    except Exception as e:
        click.echo(f"Error: {e}")


@canva.command("upload")
@click.argument("file_path")
@click.option("--name", "-n", default=None, help="Nombre del asset")
def canva_upload(file_path: str, name: str | None):
    """Subir una imagen o video a Canva."""
    from rusvel.tools.canva import upload_asset
    try:
        click.echo(f"Subiendo {file_path}...")
        asset = upload_asset(file_path, name)
        click.echo(f"Asset subido: {json.dumps(asset, indent=2, ensure_ascii=False)}")
    except Exception as e:
        click.echo(f"Error: {e}")


@canva.command("design")
@click.argument("post_id", type=int)
def canva_design(post_id: int):
    """Crear un diseno en Canva para un post."""
    from rusvel.tools.canva import create_design_for_post
    try:
        click.echo(f"Creando diseno para post #{post_id}...")
        design = create_design_for_post(post_id)
        urls = design.get("design", {}).get("urls", design.get("urls", {}))
        click.echo(f"Diseno creado!")
        if urls.get("edit_url"):
            click.echo(f"Editar: {urls['edit_url']}")
        if urls.get("view_url"):
            click.echo(f"Ver: {urls['view_url']}")
    except Exception as e:
        click.echo(f"Error: {e}")


@canva.command("designs")
def canva_list_designs():
    """Listar disenos recientes de Canva."""
    from rusvel.tools.canva import list_designs
    try:
        designs = list_designs()
        if not designs:
            click.echo("No hay disenos.")
            return
        for d in designs:
            click.echo(f"  [{d.get('id', '?')}] {d.get('title', 'Sin titulo')}")
    except Exception as e:
        click.echo(f"Error: {e}")


@cli.group()
def media():
    """Comandos de media library."""
    pass


@media.command("scan")
@click.argument("directory")
@click.option("--category", "-c", default="otros", help=f"Categoria: panchos, local, panchup, bebidas, clientes, videos, logo, vinos, bingo_musical, cumpleanos, otros")
def media_scan(directory: str, category: str):
    """Escanear una carpeta y agregar archivos a la media library."""
    from rusvel.tools.media_library import MediaLibrary
    lib = MediaLibrary()
    try:
        results = lib.scan_directory(directory, category)
        added = [r for r in results if r["status"] == "added"]
        existing = [r for r in results if r["status"] == "already_exists"]
        click.echo(f"Encontrados: {len(results)} archivos")
        click.echo(f"  Nuevos: {len(added)}")
        click.echo(f"  Ya existentes: {len(existing)}")
        for r in added:
            click.echo(f"  + [{r.get('type', '?')}] {r['file']}")
    finally:
        lib.close()


@media.command("scan-all")
@click.argument("directory")
def media_scan_all(directory: str):
    """Escanear carpeta con subcarpetas por categoria.

    Estructura esperada:
        carpeta/panchos/
        carpeta/local/
        carpeta/panchup/
        etc.
    """
    from rusvel.tools.media_library import MediaLibrary
    lib = MediaLibrary()
    try:
        results = lib.scan_nested_directory(directory)
        added = [r for r in results if r["status"] == "added"]
        click.echo(f"Total: {len(results)} archivos, {len(added)} nuevos")
        for r in added:
            click.echo(f"  + [{r.get('type', '?')}] {r['file']}")
    finally:
        lib.close()


@media.command("list")
@click.option("--category", "-c", default=None, help="Filtrar por categoria")
def media_list(category: str | None):
    """Listar assets en la media library."""
    from rusvel.tools.media_library import MediaLibrary
    lib = MediaLibrary()
    try:
        if category:
            assets = lib.get_by_category(category)
        else:
            assets = lib.get_all()

        if not assets:
            click.echo("No hay assets.")
            return

        click.echo(f"Total: {len(assets)} assets\n")
        current_cat = None
        for a in assets:
            if a.category != current_cat:
                current_cat = a.category
                click.echo(f"\n[{current_cat.upper()}]")
            canva_status = "canva" if a.uploaded_to_canva else "local"
            click.echo(f"  #{a.id} [{a.media_type}] [{canva_status}] {a.filename}")
    finally:
        lib.close()


@media.command("upload-canva")
@click.option("--id", "asset_id", type=int, default=None, help="ID de un asset especifico")
@click.option("--all", "upload_all", is_flag=True, help="Subir todos los pendientes")
def media_upload_canva(asset_id: int | None, upload_all: bool):
    """Subir assets a Canva."""
    from rusvel.tools.media_library import MediaLibrary
    lib = MediaLibrary()
    try:
        if asset_id:
            click.echo(f"Subiendo asset #{asset_id}...")
            result = lib.upload_to_canva(asset_id)
            click.echo(f"Subido! Canva ID: {result.get('id', '?')}")
        elif upload_all:
            click.echo("Subiendo todos los assets pendientes...")
            results = lib.upload_all_to_canva()
            ok = [r for r in results if r["status"] == "uploaded"]
            errors = [r for r in results if r["status"] == "error"]
            click.echo(f"\nSubidos: {len(ok)}, Errores: {len(errors)}")
            for r in errors:
                click.echo(f"  Error: {r['file']} - {r['error']}")
        else:
            click.echo("Usa --id <id> o --all")
    finally:
        lib.close()


@canva.command("templates")
def canva_list_templates():
    """Listar brand templates disponibles en Canva."""
    from rusvel.tools.brand_kit import list_brand_templates
    try:
        templates = list_brand_templates()
        if not templates:
            click.echo("No hay brand templates en tu cuenta de Canva.")
            click.echo("Crea templates en Canva > Brand Hub > Brand Templates")
            return
        for t in templates:
            click.echo(f"  [{t.get('id', '?')}] {t.get('title', 'Sin titulo')}")
    except Exception as e:
        click.echo(f"Error: {e}")


@canva.command("template-fields")
@click.argument("template_id")
def canva_template_fields(template_id: str):
    """Ver los campos autofill de un brand template."""
    from rusvel.tools.brand_kit import get_template_dataset
    try:
        dataset = get_template_dataset(template_id)
        fields = dataset.get("dataset", {})
        if not fields:
            click.echo("Este template no tiene campos autofill.")
            click.echo("Agrega campos editables en Canva para habilitarlos.")
            return
        click.echo(f"Campos disponibles ({len(fields)}):\n")
        for name, info in fields.items():
            click.echo(f"  {name}: {info.get('type', '?')}")
    except Exception as e:
        click.echo(f"Error: {e}")


@canva.command("register-template")
@click.argument("name")
@click.argument("canva_template_id")
@click.option("--type", "design_type", required=True, help="Tipo: instagram_feed, instagram_story, instagram_reel, instagram_carousel, tiktok")
@click.option("--desc", default="", help="Descripcion del template")
def canva_register_template(name: str, canva_template_id: str, design_type: str, desc: str):
    """Registrar un brand template de Canva para uso automatico."""
    from rusvel.tools.brand_kit import register_template
    try:
        t = register_template(name, design_type, canva_template_id, desc)
        click.echo(f"Template registrado: #{t.id} '{name}' -> {design_type}")
    except Exception as e:
        click.echo(f"Error: {e}")


@canva.command("registered")
def canva_registered_templates():
    """Listar templates registrados localmente."""
    from rusvel.tools.brand_kit import get_all_templates
    try:
        templates = get_all_templates()
        if not templates:
            click.echo("No hay templates registrados.")
            click.echo("Usa 'rusvel canva register-template' para registrar uno.")
            return
        for t in templates:
            click.echo(f"  #{t.id} [{t.design_type}] {t.name} -> {t.canva_design_id}")
    except Exception as e:
        click.echo(f"Error: {e}")


@canva.command("autofill")
@click.argument("post_id", type=int)
@click.option("--template", "-t", "template_id", type=int, default=None, help="ID del template registrado")
def canva_autofill(post_id: int, template_id: int | None):
    """Crear diseno autofill para un post usando brand template."""
    from rusvel.tools.brand_kit import create_design_for_post_with_template
    try:
        click.echo(f"Creando diseno para post #{post_id}...")
        result = create_design_for_post_with_template(post_id, template_id)
        design = result.get("design", result)
        urls = design.get("urls", {})
        click.echo(f"Diseno creado!")
        if urls.get("edit_url"):
            click.echo(f"Editar: {urls['edit_url']}")
        if urls.get("view_url"):
            click.echo(f"Ver: {urls['view_url']}")
    except Exception as e:
        click.echo(f"Error: {e}")


@media.command("upload-hosting")
@click.option("--id", "asset_id", type=int, default=None, help="ID de un asset especifico")
@click.option("--all", "upload_all", is_flag=True, help="Subir todos los pendientes")
def media_upload_hosting(asset_id: int | None, upload_all: bool):
    """Subir assets al hosting para obtener URLs publicas."""
    from rusvel.tools.hosting import upload_image, upload_all_media_assets
    if asset_id:
        from rusvel.db.database import init_db, get_session, MediaAssetDB
        init_db()
        session = get_session()
        try:
            asset = session.get(MediaAssetDB, asset_id)
            if not asset or not asset.local_path:
                click.echo(f"Asset #{asset_id} no encontrado o sin path local.")
                return
            click.echo(f"Subiendo #{asset_id} {asset.filename}...")
            url = upload_image(asset.local_path)
            asset.public_url = url
            session.commit()
            click.echo(f"URL: {url}")
        except Exception as e:
            click.echo(f"Error: {e}")
        finally:
            session.close()
    elif upload_all:
        click.echo("Subiendo assets al hosting...")
        results = upload_all_media_assets()
        if not results:
            click.echo("No hay assets pendientes de subir.")
            return
        ok = [r for r in results if r["status"] == "uploaded"]
        errors = [r for r in results if r["status"] == "error"]
        for r in ok:
            click.echo(f"  #{r['id']} {r['filename']} -> {r['url']}")
        for r in errors:
            click.echo(f"  #{r['id']} {r['filename']} ERROR: {r['error']}")
        click.echo(f"\nSubidos: {len(ok)}, Errores: {len(errors)}")
    else:
        click.echo("Usa --id <id> o --all")


if __name__ == "__main__":
    cli()
