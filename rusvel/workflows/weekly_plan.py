"""Weekly plan workflow — end-to-end content planning for the week.

Orchestrates: Strategy → Content Creation → Submit for Approval
"""
from __future__ import annotations

from rusvel.agents.orchestrator import run
from rusvel.db.database import init_db


def run_weekly_plan(theme: str | None = None, budget: float | None = None) -> str:
    """Execute a full weekly planning cycle.

    The orchestrator will:
    1. Ask the strategist for the week's focus and plan
    2. Generate content based on the strategy
    3. Submit all generated content for approval
    4. Provide a summary of what was created

    Args:
        theme: Optional focus theme
        budget: Optional weekly ad budget in ARS

    Returns:
        Summary of everything that was done
    """
    init_db()

    instruction = (
        "Necesito que planifiques la semana completa de contenido para Rusvel. "
        "Seguí estos pasos en orden:\n\n"
        "1. Primero, generá la estrategia semanal"
    )

    if theme:
        instruction += f" con foco en: {theme}"
    if budget:
        instruction += f" y presupuesto semanal de ${budget:,.0f} ARS"

    instruction += (
        "\n2. Después, generá el contenido basándote en la estrategia "
        "(al menos 7 posts, uno por día, mezclando formatos)\n"
        "3. Finalmente, dá un resumen de todo lo que se generó "
        "con los IDs de los posts para que pueda revisarlos\n\n"
        "Ejecutá todo paso a paso."
    )

    return run(instruction)
