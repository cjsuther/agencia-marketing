"""Orchestrator Agent — coordinates all subagents to execute high-level commands.

The orchestrator receives natural language instructions and delegates to
the appropriate subagents, combining their outputs into a cohesive result.
"""
from __future__ import annotations

import json

import anthropic

from rusvel.config import ANTHROPIC_API_KEY, CLAUDE_MODEL, load_prompt
from rusvel.db.database import init_db


ORCHESTRATOR_SYSTEM = """Sos el director de la agencia de marketing de Rusvel, una panchería gourmet en Saavedra, Buenos Aires.

## Tu Rol
Coordinás un equipo de agentes especializados para gestionar el marketing de Rusvel. Recibís instrucciones de alto nivel y delegás al agente correcto.

## Tu Equipo
1. **Content Creator**: Genera posts, captions, hashtags, scripts de reels
2. **Strategist**: Planifica campañas, analiza competencia, define estrategia semanal
3. **Scheduler**: Programa posts en el calendario con los mejores horarios
4. **Analytics**: Genera reportes de métricas y recomienda optimizaciones
5. **Campaign Manager**: Gestiona campañas pagas, presupuesto y A/B testing

## Cómo Trabajás
Cuando recibís una instrucción:
1. Analizá qué agentes necesitás involucrar
2. Definí el orden de ejecución
3. Ejecutá cada paso llamando a las funciones disponibles
4. Consolidá los resultados en una respuesta clara

## Funciones Disponibles
- generate_content(prompt) → genera contenido
- plan_weekly_strategy(theme, budget) → planifica la semana
- plan_campaign(name, objective, days, budget) → diseña campañas
- generate_report(days, type) → reportes de métricas
- schedule_approved() → programa posts aprobados
- get_ad_recommendations(budget) → recomendaciones de pauta
- analyze_competition() → análisis competitivo

Respondé siempre en español argentino, de forma clara y accionable.
"""


# Tool definitions for the orchestrator
TOOLS = [
    {
        "name": "generate_content",
        "description": "Genera contenido (posts, captions, hashtags, scripts) usando el Content Creator Agent",
        "input_schema": {
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "Instrucción para el content creator (ej: 'Generá 3 posts de food porn')"
                }
            },
            "required": ["prompt"]
        }
    },
    {
        "name": "plan_weekly_strategy",
        "description": "Planifica la estrategia de contenido para la próxima semana",
        "input_schema": {
            "type": "object",
            "properties": {
                "theme": {
                    "type": "string",
                    "description": "Tema o foco opcional de la semana"
                },
                "budget": {
                    "type": "number",
                    "description": "Presupuesto semanal en ARS (opcional)"
                }
            }
        }
    },
    {
        "name": "plan_campaign",
        "description": "Diseña una campaña de marketing completa",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Nombre de la campaña"},
                "objective": {"type": "string", "description": "Objetivo de la campaña"},
                "duration_days": {"type": "integer", "description": "Duración en días", "default": 14},
                "budget": {"type": "number", "description": "Presupuesto total en ARS"}
            },
            "required": ["name", "objective"]
        }
    },
    {
        "name": "generate_report",
        "description": "Genera un reporte de métricas y analytics",
        "input_schema": {
            "type": "object",
            "properties": {
                "period_days": {"type": "integer", "description": "Período en días (7=semanal, 30=mensual)", "default": 7},
                "report_type": {"type": "string", "enum": ["semanal", "mensual"], "default": "semanal"}
            }
        }
    },
    {
        "name": "schedule_approved",
        "description": "Programa en el calendario todos los posts aprobados que aún no están programados",
        "input_schema": {
            "type": "object",
            "properties": {}
        }
    },
    {
        "name": "get_ad_recommendations",
        "description": "Obtiene recomendaciones de pauta publicitaria y distribución de presupuesto",
        "input_schema": {
            "type": "object",
            "properties": {
                "monthly_budget": {"type": "number", "description": "Presupuesto mensual en ARS"}
            }
        }
    },
    {
        "name": "analyze_competition",
        "description": "Analiza la competencia y da recomendaciones de diferenciación",
        "input_schema": {
            "type": "object",
            "properties": {}
        }
    },
]


def _execute_tool(tool_name: str, tool_input: dict) -> str:
    """Execute a tool call from the orchestrator."""
    try:
        if tool_name == "generate_content":
            from rusvel.agents.content_creator import generate_content
            posts, raw = generate_content(tool_input["prompt"])
            if posts:
                return f"Se generaron {len(posts)} posts. IDs: {[p.id for p in posts]}\n\n{raw}"
            return raw

        elif tool_name == "plan_weekly_strategy":
            from rusvel.agents.strategist import plan_weekly_strategy
            return plan_weekly_strategy(
                theme=tool_input.get("theme"),
                budget=tool_input.get("budget"),
            )

        elif tool_name == "plan_campaign":
            from rusvel.agents.strategist import plan_campaign
            return plan_campaign(
                name=tool_input["name"],
                objective=tool_input["objective"],
                duration_days=tool_input.get("duration_days", 14),
                budget=tool_input.get("budget"),
            )

        elif tool_name == "generate_report":
            from rusvel.agents.analytics import generate_report
            return generate_report(
                period_days=tool_input.get("period_days", 7),
                report_type=tool_input.get("report_type", "semanal"),
            )

        elif tool_name == "schedule_approved":
            from rusvel.agents.scheduler import schedule_approved_content
            results = schedule_approved_content()
            if not results:
                return "No hay posts aprobados para programar."
            return json.dumps(results, indent=2, ensure_ascii=False)

        elif tool_name == "get_ad_recommendations":
            from rusvel.agents.campaign_manager import get_ad_recommendations
            return get_ad_recommendations(tool_input.get("monthly_budget"))

        elif tool_name == "analyze_competition":
            from rusvel.agents.strategist import analyze_competition
            return analyze_competition()

        else:
            return f"Tool '{tool_name}' not found."

    except Exception as e:
        return f"Error ejecutando {tool_name}: {e}"


def run(instruction: str, max_iterations: int = 5) -> str:
    """Run the orchestrator with a high-level instruction.

    The orchestrator can call multiple tools in sequence to fulfill
    the instruction, using Claude's tool use capability.

    Args:
        instruction: Natural language instruction
        max_iterations: Max tool call rounds

    Returns:
        Final response text
    """
    init_db()
    brand_guide = load_prompt("brand_guide.md")
    system = f"{ORCHESTRATOR_SYSTEM}\n\n---\n\n## Guía de Marca\n\n{brand_guide}"

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    messages = [{"role": "user", "content": instruction}]

    for _ in range(max_iterations):
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=4096,
            system=system,
            tools=TOOLS,
            messages=messages,
        )

        # Check if there are tool calls
        tool_calls = [block for block in response.content if block.type == "tool_use"]

        if not tool_calls:
            # No more tool calls — return the text response
            text_blocks = [block.text for block in response.content if block.type == "text"]
            return "\n".join(text_blocks)

        # Process tool calls
        messages.append({"role": "assistant", "content": response.content})

        tool_results = []
        for tool_call in tool_calls:
            result = _execute_tool(tool_call.name, tool_call.input)
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tool_call.id,
                "content": result[:8000],  # Truncate to avoid token limits
            })

        messages.append({"role": "user", "content": tool_results})

    # If we hit max iterations, get a final summary
    messages.append({
        "role": "user",
        "content": [{"type": "text", "text": "Resumí todo lo que hiciste hasta ahora en una respuesta final."}],
    })
    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2000,
        system=system,
        messages=messages,
    )
    text_blocks = [block.text for block in response.content if block.type == "text"]
    return "\n".join(text_blocks)
