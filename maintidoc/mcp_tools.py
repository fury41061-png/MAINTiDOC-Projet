"""Les outils exposés par le serveur MCP.

Les fonctions sont des fonctions Python normales : le serveur MCP les enregistre,
et le client local peut les appeler directement quand le SDK MCP n'est pas installé.
Dans les deux cas, les contrôles sont faits par :class:`MaintenanceService`.
"""

from __future__ import annotations

from typing import Any

from .maintenance import MaintenanceService

_service: MaintenanceService | None = None


def set_service(service: MaintenanceService | None) -> None:
    """Remplace le service utilisé par les outils (utile pour les tests)."""
    global _service
    _service = service


def get_service() -> MaintenanceService:
    global _service
    if _service is None:
        _service = MaintenanceService()
    return _service


def get_equipment_history(equipment_id: str) -> dict[str, Any]:
    """Consulte l'historique des interventions d'un équipement (ex. P-101)."""
    return get_service().equipment_history(equipment_id)


def get_open_tickets(equipment_id: str) -> dict[str, Any]:
    """Consulte les tickets ouverts d'un équipement."""
    return get_service().open_tickets(equipment_id)


def prepare_ticket(equipment_id: str, title: str, description: str) -> dict[str, Any]:
    """Prépare un brouillon de ticket et renvoie un token d'approbation signé. Ne crée rien."""
    return get_service().prepare_ticket(equipment_id, title, description)


def create_ticket(
    equipment_id: str,
    title: str,
    description: str,
    approval_token: str,
) -> dict[str, Any]:
    """Crée un ticket après vérification du token, des droits et de l'idempotence."""
    return get_service().create_ticket(equipment_id, title, description, approval_token)


def cancel_approval(approval_token: str) -> dict[str, Any]:
    """Annule une approbation en attente."""
    return get_service().cancel_approval(approval_token)


TOOLS = (
    get_equipment_history,
    get_open_tickets,
    prepare_ticket,
    create_ticket,
    cancel_approval,
)
