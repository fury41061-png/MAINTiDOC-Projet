"""Workflow LangGraph de l'étape 3 : consultation, brouillon, approbation, création.

Le graphe est interrompu avant la création du ticket (``interrupt``). L'interface
ou le script de démo reprend avec ``Command(resume=...)``. Le token d'approbation
est signé par le serveur et lié au contenu exact et à l'utilisateur : changer une
seule lettre du brouillon ou changer d'utilisateur fait échouer la création.

Le point d'entrée à utiliser depuis Streamlit est ``graph`` (client en mémoire).
Pour tester le vrai transport MCP, construire un graphe avec
``build_graph(MaintenanceMCPClient(mode="stdio"))``.
"""

from __future__ import annotations

import re
from typing import Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .mcp_client import MaintenanceMCPClient
from .utils import truncate

EQUIPMENT_RE = re.compile(r"\b(?:P-\d{3}|CAP-\d{2}[A-Z]?|A-\d{3})\b", re.IGNORECASE)
TICKET_WORDS = re.compile(r"\b(ticket|intervention|historique|voyant|panne|consigne|signal|obsol)\w*\b", re.IGNORECASE)


class TicketState(TypedDict, total=False):
    question: str
    equipment_id: str
    user: str
    title: str
    description: str
    answer: str
    sources: list[dict[str, Any]]
    history: dict[str, Any]
    open_tickets: dict[str, Any]
    draft: dict[str, Any]
    approval_token: str
    ticket_id: str
    approval: dict[str, Any]
    ticket: dict[str, Any]
    allowed: bool
    notes: list[str]
    result: dict[str, Any]


def detect_equipment(question: str) -> str:
    found = EQUIPMENT_RE.search(question or "")
    return found.group(0).upper() if found else ""


def _note(state: TicketState, message: str) -> list[str]:
    notes = list(state.get("notes", []))
    notes.append(message)
    return notes


def build_graph(client: MaintenanceMCPClient | None = None, ctx: Any = None, checkpointer: Any = None):
    """Compile le graphe. ``ctx`` est un IndexContext optionnel pour la réponse sourcée."""
    client = client or MaintenanceMCPClient()
    checkpointer = checkpointer or InMemorySaver()

    def understand(state: TicketState) -> dict[str, Any]:
        question = state.get("question", "")
        equipment = _clean_id(state.get("equipment_id")) or detect_equipment(question)
        update: dict[str, Any] = {
            "equipment_id": equipment,
            "notes": [],
            "allowed": bool(equipment),
        }
        if not equipment:
            update["notes"] = _note(state, "Aucun identifiant d'équipement détecté (ex. P-101).")
        if ctx is not None:
            try:
                from .rag import rag_answer

                answer = rag_answer(question, ctx)
                update["answer"] = answer.get("answer", "")
                update["sources"] = answer.get("sources", [])
            except Exception as exc:  # le RAG ne doit pas bloquer la partie tickets
                update["notes"] = _note(state, f"Recherche documentaire indisponible : {exc}")
        if not TICKET_WORDS.search(question) and not state.get("title"):
            update["notes"] = _note(state, "Question documentaire : aucun brouillon de ticket nécessaire.")
        return update

    def consult(state: TicketState) -> dict[str, Any]:
        equipment = state.get("equipment_id", "")
        history = client.history(equipment)
        tickets = client.open_tickets(equipment)
        notes = list(state.get("notes", []))
        if history.get("status") != "ok":
            notes.append(history.get("reason", "Historique indisponible."))
        if tickets.get("status") != "ok":
            notes.append(tickets.get("reason", "Tickets indisponibles."))
        return {
            "history": history,
            "open_tickets": tickets,
            "allowed": history.get("status") == "ok" and tickets.get("status") == "ok",
            "notes": notes,
        }

    def draft(state: TicketState) -> dict[str, Any]:
        question = state.get("question", "")
        title = state.get("title") or truncate(question.split("\n")[0], 80) or "Intervention de maintenance"
        description = state.get("description") or truncate(question, 400)
        result = client.prepare_ticket(state.get("equipment_id", ""), title, description)
        notes = list(state.get("notes", []))
        if result.get("status") != "draft":
            notes.append(result.get("reason", "Impossible de préparer le ticket."))
        return {
            "draft": result.get("draft", {}),
            "approval_token": result.get("approval_token", ""),
            "ticket_id": result.get("ticket_id", ""),
            "allowed": result.get("status") == "draft",
            "notes": notes,
        }

    def wait_approval(state: TicketState) -> dict[str, Any]:
        # Aucun effet de bord ici : le nœud peut être rejoué sans tout recréer.
        decision = interrupt({
            "type": "approval",
            "ticket_id": state.get("ticket_id"),
            "draft": state.get("draft"),
            "approval_token": state.get("approval_token"),
            "message": "Le ticket n'est créé qu'après approbation explicite.",
        })
        if not isinstance(decision, dict):
            decision = {"approved": bool(decision)}
        return {"approval": decision}

    def create(state: TicketState) -> dict[str, Any]:
        approval = state.get("approval", {})
        token = state.get("approval_token", "")
        notes = list(state.get("notes", []))
        draft = state.get("draft", {})
        if not approval.get("approved"):
            if token:
                cancelled = client.cancel(token)
                notes.append(cancelled.get("reason", "Approbation annulée."))
            return {"ticket": {"status": "cancelled"}, "notes": notes}
        ticket = client.create_ticket(
            draft.get("equipment_id", state.get("equipment_id", "")),
            draft.get("title", ""),
            draft.get("description", ""),
            token,
        )
        if ticket.get("status") != "ok":
            notes.append(ticket.get("reason", "Création refusée par le serveur."))
        return {"ticket": ticket, "notes": notes}

    def finish(state: TicketState) -> dict[str, Any]:
        return {
            "result": {
                "answer": state.get("answer", ""),
                "sources": state.get("sources", []),
                "equipment_id": state.get("equipment_id", ""),
                "history": state.get("history", {}),
                "open_tickets": state.get("open_tickets", {}),
                "draft": state.get("draft", {}),
                "ticket_id": state.get("ticket_id", ""),
                "ticket": state.get("ticket", {}),
                "notes": state.get("notes", []),
            }
        }

    def after_understand(state: TicketState) -> str:
        return "consult" if state.get("equipment_id") else "finish"

    def after_consult(state: TicketState) -> str:
        wants_ticket = TICKET_WORDS.search(state.get("question", "")) or state.get("title")
        return "draft" if state.get("allowed") and wants_ticket else "finish"

    def after_draft(state: TicketState) -> str:
        return "wait_approval" if state.get("allowed") else "finish"

    workflow = StateGraph(TicketState)
    workflow.add_node("understand", understand)
    workflow.add_node("consult", consult)
    workflow.add_node("draft", draft)
    workflow.add_node("wait_approval", wait_approval)
    workflow.add_node("create", create)
    workflow.add_node("finish", finish)
    workflow.add_edge(START, "understand")
    workflow.add_conditional_edges("understand", after_understand, {"consult": "consult", "finish": "finish"})
    workflow.add_conditional_edges("consult", after_consult, {"draft": "draft", "finish": "finish"})
    workflow.add_conditional_edges("draft", after_draft, {"wait_approval": "wait_approval", "finish": "finish"})
    workflow.add_edge("wait_approval", "create")
    workflow.add_edge("create", "finish")
    workflow.add_edge("finish", END)
    return workflow.compile(checkpointer=checkpointer)


def _clean_id(value: str | None) -> str:
    return (value or "").strip().upper()


graph = build_graph()

__all__ = ["TicketState", "build_graph", "detect_equipment", "graph", "Command"]
