# Plan: Agencia de Marketing IA para Rusvel

## Contexto

Rusvel (@somosrusvel) es una panchería gourmet en Saavedra, Buenos Aires, que necesita un sistema de agentes de IA para gestionar sus campañas de marketing en Instagram y TikTok. El sistema debe generar contenido, planificar campañas, gestionar presupuesto y reportar métricas, con aprobación humana antes de publicar.

**Negocio**: Panchos gourmet con opciones veganas, keto y sin TACC. Shows de standup los miércoles (Panchup @panch.up), bingos musicales, cumpleaños. Bebidas: vinos, vermú, limonadas, tragos. También papas con magia, buñuelos de acelga, wraps de pollo.

## Arquitectura: Sistema Multi-Agente

```
                    ┌─────────────┐
                    │ Orchestrator │
                    └──────┬──────┘
          ┌────────┬───────┼───────┬──────────┐
          ▼        ▼       ▼       ▼          ▼
    ┌──────────┐┌────────┐┌─────┐┌─────────┐┌────────┐
    │ Content  ││Strategy││Sched││Analytics││Campaign│
    │ Creator  ││        ││uler ││         ││Manager │
    └──────────┘└────────┘└─────┘└─────────┘└────────┘
          │        │       │       │          │
          └────────┴───────┼───────┴──────────┘
                           ▼
                    ┌─────────────┐
                    │  SQLite DB  │
                    └─────────────┘
                           ▼
                    ┌─────────────┐
                    │  Dashboard  │ ← Aprobación humana
                    │  (FastAPI)  │
                    └─────────────┘
```

## Estructura del Proyecto

```
agencia-marketing/
├── pyproject.toml
├── .env.example
├── .gitignore
├── rusvel/
│   ├── __init__.py
│   ├── config.py                # Settings y constantes
│   ├── main.py                  # CLI entry point
│   ├── agents/
│   │   ├── orchestrator.py      # Coordina subagentes
│   │   ├── content_creator.py   # Genera posts, captions, scripts de reels
│   │   ├── strategist.py        # Análisis competencia, planifica campañas
│   │   ├── scheduler.py         # Calendario de contenido
│   │   ├── analytics.py         # Métricas y reportes
│   │   └── campaign_manager.py  # Campañas pagas, presupuesto, A/B testing
│   ├── tools/
│   │   ├── instagram.py         # Meta Graph API (publicar, insights)
│   │   ├── tiktok.py            # TikTok Content Posting API
│   │   ├── canva.py             # Canva Connect API (OAuth, diseños, assets)
│   │   ├── brand_kit.py         # Brand templates y autofill
│   │   ├── media_library.py     # Gestión de fotos y videos
│   │   ├── calendar_tools.py    # CRUD calendario en DB
│   │   ├── analytics_tools.py   # Fetch/store métricas
│   │   ├── budget_tools.py      # Tracking de presupuesto
│   │   └── approval.py          # Enviar contenido a aprobación
│   ├── models/
│   │   ├── content.py           # ContentPost, ReelScript, HashtagSet
│   │   ├── campaign.py          # Campaign, AdRecommendation
│   │   ├── calendar.py          # CalendarEntry
│   │   └── metrics.py           # MetricSnapshot, AccountMetrics
│   ├── db/
│   │   ├── database.py          # SQLite + SQLAlchemy
│   │   └── repositories.py      # Data access layer
│   ├── workflows/
│   │   ├── weekly_plan.py       # Plan semanal de contenido
│   │   ├── daily_publish.py     # Publicar contenido aprobado
│   │   └── monthly_report.py    # Reporte mensual
│   └── web/
│       ├── app.py               # FastAPI dashboard
│       ├── routes.py            # Endpoints aprobación + calendario
│       └── templates/           # Jinja2 (queue, review, calendar)
├── prompts/
│   ├── brand_guide.md           # Voz de marca, pilares de contenido
│   ├── content_creator.md
│   ├── strategist.md
│   ├── scheduler.md
│   ├── analytics.md
│   └── campaign_manager.md
├── data/                        # SQLite DB (gitignored)
└── tests/
```

## Fases de Implementación

### Fase 1: Fundación ✅
- [x] Inicializar proyecto con `pyproject.toml` y dependencias
- [x] Crear modelos Pydantic (`rusvel/models/`)
- [x] Configurar SQLite + SQLAlchemy (`rusvel/db/`)
- [x] Escribir `prompts/brand_guide.md` con voz de Rusvel
- [x] Implementar **Content Creator Agent** standalone
- [x] CLI básico para interactuar con el agente

### Fase 2: Dashboard de Aprobación + Calendario ✅
- [x] Dashboard FastAPI con cola de aprobación
- [x] Tool `approval` para que agentes envíen contenido a revisión
- [x] **Scheduler Agent** que gestiona el calendario
- [x] Vista de calendario en el dashboard

### Fase 2.5: Integración con Canva ✅
- [x] OAuth2 PKCE flow para autenticación con Canva
- [x] Upload de assets (fotos/videos) a Canva
- [x] Creación de diseños con dimensiones correctas por plataforma
- [x] Media library: sistema de subida y organización de assets por categoría
- [x] Brand templates: registro y autofill automático desde posts
- [x] Generación automática: agente genera contenido → se crea diseño en Canva

### Fase 3: Integración con Plataformas ✅
- [x] Implementar `tools/instagram.py` (publicar foto, carousel, reel, story + insights)
- [x] Workflow `daily_publish` (revisa calendario, publica, actualiza estados)
- [x] Comandos CLI: `rusvel publish`, `rusvel ig info`, `rusvel ig recent`, `rusvel ig insights`
- [x] Configurar Meta App + Instagram Graph API credentials
- ~~TikTok descartado: API no aprueba apps para uso interno~~

### Fase 4: Estrategia + Analytics ✅
- [x] **Analytics Agent**: reportes semanales/mensuales, análisis de posts individuales
- [x] **Analytics Tools**: repositorio de métricas, fetch de IG, agregaciones
- [x] **Strategist Agent**: planificación semanal, campañas, análisis de competencia
- [x] Workflow `monthly_report` y `weekly_report`
- [x] Comandos CLI: `rusvel report`, `rusvel analyze`, `rusvel strategy`, `rusvel campaign`, `rusvel competition`

### Fase 5: Campañas Pagas + Orquestación Completa (pendiente)
- [ ] **Campaign Manager Agent**: recomendaciones de pauta, A/B testing, ROI
- [ ] `budget_tools` para tracking de gasto
- [ ] **Orchestrator Agent** que coordina todos los subagentes
- [ ] Workflow `weekly_plan` end-to-end

### Fase 5: Campañas Pagas + Orquestación Completa ✅ (IMPLEMENTADO)
- [x] **Campaign Manager Agent**: recomendaciones de pauta, A/B testing, evaluación
- [x] `budget_tools` para tracking de gasto y campañas
- [x] **Orchestrator Agent** con tool use que coordina todos los subagentes
- [x] Workflow `weekly_plan` end-to-end
- [x] Comandos: `rusvel ask`, `rusvel plan-week`, `rusvel ads`, `rusvel budget`

### Fase 6: Pulido (pendiente)
- [ ] Notificaciones Telegram para aprobaciones
- [ ] Error handling y retry logic
- [ ] Rate limiting para APIs
- [ ] Logging y monitoreo

## Cómo Ejecutar

```bash
# 1. Ir al directorio del proyecto
cd /Users/cristiansuther/Work/claude/agencia-marketing

# 2. Activar el entorno virtual
source .venv/bin/activate

# 3. Ejecutar comandos
python -m rusvel.main <comando>
```

## Comandos CLI Disponibles

```bash
# Generación de contenido
rusvel generate "prompt"          # Generar posts con IA
rusvel weekly -t "tema"           # Plan semanal

# Gestión de posts
rusvel list-posts -s draft        # Listar por estado
rusvel view <id>                  # Ver detalle
rusvel approve <id>               # Aprobar
rusvel reject <id> -n "razón"     # Rechazar
rusvel schedule                   # Programar aprobados

# Dashboard web
rusvel dashboard                  # http://localhost:8000

# Canva
rusvel canva auth                 # Autenticarse
rusvel canva profile              # Ver perfil
rusvel canva design <post_id>     # Crear diseño
rusvel canva autofill <post_id>   # Autofill con brand template
rusvel canva templates            # Listar brand templates
rusvel canva template-fields <id> # Ver campos de un template
rusvel canva register-template    # Registrar template
rusvel canva registered           # Templates registrados
rusvel canva upload <archivo>     # Subir asset
rusvel canva designs              # Listar diseños

# Media library
rusvel media scan <dir> -c cat    # Escanear carpeta
rusvel media scan-all <dir>       # Escanear con subcarpetas
rusvel media list -c categoría    # Listar assets
rusvel media upload-canva --all   # Subir todo a Canva

# Publicación
rusvel publish                   # Publicar contenido programado

# Instagram
rusvel ig info                   # Info de la cuenta
rusvel ig recent                 # Posts recientes
rusvel ig insights               # Métricas de la cuenta

# Analytics y Estrategia
rusvel report -p semanal         # Reporte semanal
rusvel report -p mensual         # Reporte mensual
rusvel analyze <post_id>         # Analizar un post
rusvel strategy -t "tema"        # Estrategia semanal
rusvel campaign "nombre" "obj"   # Planificar campaña
rusvel competition               # Análisis de competencia

# Orchestrator (agente principal)
rusvel ask "instrucción"         # Hablar con el orchestrator
rusvel plan-week -t "tema"       # Planificar semana completa end-to-end

# Campañas y presupuesto
rusvel ads -b 10000              # Recomendaciones de pauta
rusvel budget summary            # Resumen de presupuesto
rusvel budget spend 5000 "desc"  # Registrar un gasto
```

## Variables de Entorno (.env)

```
ANTHROPIC_API_KEY=sk-ant-...
CLAUDE_MODEL=claude-sonnet-4-20250514

# Canva
CANVA_CLIENT_ID=...
CANVA_CLIENT_SECRET=...

# Instagram / Meta
META_APP_ID=...
META_APP_SECRET=...
INSTAGRAM_ACCESS_TOKEN=...
INSTAGRAM_BUSINESS_ACCOUNT_ID=...

# TikTok
TIKTOK_CLIENT_KEY=...
TIKTOK_CLIENT_SECRET=...
TIKTOK_ACCESS_TOKEN=...

DATABASE_URL=sqlite:///data/rusvel.db
```

## Costos Estimados

- **Claude API**: ~$0.50-1.00/semana usando Sonnet para todos los agentes
- **Canva Pro**: plan existente del usuario
- **APIs Meta/TikTok**: Gratis para publicación orgánica
- **Hosting**: Puede correr localmente o en un VPS de $5-10/mes
- **Base de datos**: SQLite, gratis
