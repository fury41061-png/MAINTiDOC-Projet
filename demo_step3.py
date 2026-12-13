"""Démonstration bout en bout de l'étape 3 (L3.6).

    python demo_step3.py                       # approbation interactive, client mémoire
    python demo_step3.py --approve             # approbation automatique
    python demo_step3.py --refuse              # refus : aucun ticket créé
    python demo_step3.py --transport stdio     # vrai serveur MCP en sous-processus

Le script montre les deux arrêts du workflow : le graphe s'interrompt pour
l'approbation humaine, puis reprend avec ``Command(resume=...)``.
"""

from __future__ import annotations

import argparse
import json
import uuid

from maintidoc.mcp_client import MaintenanceMCPClient
from maintidoc.workflow import Command, build_graph


def show(title: str, data: dict) -> None:
    print(f"\n=== {title} ===")
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="MAINTiDOC — démo MCP + tickets (étape 3)")
    parser.add_argument("--question", default="Le voyant orange sur P-101, consulte l'historique et prépare un ticket.")
    parser.add_argument("--equipment", default="P-101")
    parser.add_argument("--user", default="tech-demo")
    parser.add_argument("--title", default="Vérification du voyant orange")
    parser.add_argument("--description", default="Contrôle du connecteur du capteur de température.")
    parser.add_argument("--transport", choices=["memory", "stdio"], default="memory")
    parser.add_argument("--approve", action="store_true")
    parser.add_argument("--refuse", action="store_true")
    args = parser.parse_args()

    client = MaintenanceMCPClient(user=args.user, mode=args.transport)
    graph = build_graph(client)
    config = {"configurable": {"thread_id": uuid.uuid4().hex}}

    state = graph.invoke(
        {
            "question": args.question,
            "equipment_id": args.equipment,
            "title": args.title,
            "description": args.description,
            "user": args.user,
        },
        config,
    )
    show("Après consultation MCP et préparation", {
        "equipment_id": state.get("equipment_id"),
        "history": state.get("history"),
        "open_tickets": state.get("open_tickets"),
        "draft": state.get("draft"),
        "ticket_id": state.get("ticket_id"),
        "notes": state.get("notes", []),
    })

    if not state.get("__interrupt__"):
        print("\nLe workflow s'est terminé avant l'approbation (voir les notes).")
        return

    show("Demande d'approbation (workflow interrompu)", {
        "ticket_id": state.get("ticket_id"),
        "draft": state.get("draft"),
        "approval_token": state.get("approval_token"),
    })

    if args.approve:
        approved = True
    elif args.refuse:
        approved = False
    else:
        answer = input("\nApprouver la création du ticket ? [y/N] ").strip().lower()
        approved = answer in {"y", "yes", "oui", "o"}

    final = graph.invoke(Command(resume={"approved": approved, "user": args.user}), config)
    show("Résultat final", final["result"])


if __name__ == "__main__":
    main()
