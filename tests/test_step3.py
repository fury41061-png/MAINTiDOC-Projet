"""Tests de l'étape 3 : contrôles serveur, outils MCP et workflow d'approbation.

Lancement : python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import unittest
import uuid

from maintidoc import mcp_tools
from maintidoc.maintenance import MaintenanceService, UserPolicy
from maintidoc.mcp_client import MaintenanceMCPClient
from maintidoc.workflow import build_graph, Command


def service(user: str = "tech-demo", **kwargs) -> MaintenanceService:
    return MaintenanceService(
        user=user,
        secret="test-secret",
        persist=False,
        **kwargs,
    )


class MaintenanceServiceTests(unittest.TestCase):
    def test_access_control(self) -> None:
        svc = service()
        self.assertEqual(svc.equipment_history("P-101")["status"], "ok")
        denied = svc.equipment_history("P-999")
        self.assertEqual(denied["status"], "refused")
        observer = service("observateur")
        self.assertEqual(observer.open_tickets("P-102")["status"], "refused")
        self.assertEqual(observer.prepare_ticket("P-101", "Titre", "Description")["status"], "refused")

    def test_no_ticket_without_approval(self) -> None:
        svc = service()
        result = svc.create_ticket("P-101", "Titre", "Description", "")
        self.assertEqual(result["status"], "refused")

    def test_tampered_content_is_refused(self) -> None:
        svc = service()
        draft = svc.prepare_ticket("P-101", "Voyant orange", "Vérifier le connecteur")
        self.assertEqual(draft["status"], "draft")
        result = svc.create_ticket(
            "P-101", "Voyant orange", "Vérifier le connecteur", draft["approval_token"]
        )
        self.assertEqual(result["status"], "ok")
        tampered = svc.prepare_ticket("P-101", "Voyant orange", "Texte modifié")
        forged = svc.create_ticket("P-101", "Voyant orange", "Texte modifié", draft["approval_token"])
        self.assertEqual(forged["status"], "refused")
        self.assertEqual(tampered["status"], "draft")

    def test_token_is_bound_to_user(self) -> None:
        policies = {
            "tech-demo": UserPolicy("tech-demo", "technicien", ["P-101"], True),
            "autre": UserPolicy("autre", "technicien", ["P-101"], True),
        }
        svc = service(policies=policies)
        draft = svc.prepare_ticket("P-101", "Titre", "Description")
        result = svc.create_ticket(
            "P-101", "Titre", "Description", draft["approval_token"], user="autre"
        )
        self.assertEqual(result["status"], "refused")
        self.assertIn("autre utilisateur", result["reason"])

    def test_expired_token(self) -> None:
        svc = service(ttl_seconds=-1)
        draft = svc.prepare_ticket("P-101", "Titre", "Description")
        result = svc.create_ticket("P-101", "Titre", "Description", draft["approval_token"])
        self.assertEqual(result["status"], "refused")
        self.assertIn("expiré", result["reason"])

    def test_idempotency(self) -> None:
        svc = service()
        first = svc.prepare_ticket("P-101", "Contrôle", "Description")
        a = svc.create_ticket("P-101", "Contrôle", "Description", first["approval_token"])
        second = svc.prepare_ticket("P-101", "Contrôle", "Description")
        b = svc.create_ticket("P-101", "Contrôle", "Description", second["approval_token"])
        self.assertEqual(a["status"], "ok")
        self.assertEqual(b["status"], "ok")
        self.assertTrue(b["duplicate"])
        self.assertEqual(a["ticket"]["id"], b["ticket"]["id"])

    def test_reused_token(self) -> None:
        svc = service()
        draft = svc.prepare_ticket("P-101", "Contrôle", "Description")
        svc.create_ticket("P-101", "Contrôle", "Description", draft["approval_token"])
        again = svc.create_ticket("P-101", "Contrôle", "Description", draft["approval_token"])
        self.assertTrue(again.get("duplicate"))

    def test_cancel_approval(self) -> None:
        svc = service()
        draft = svc.prepare_ticket("P-101", "Contrôle", "Description")
        self.assertEqual(svc.cancel_approval(draft["approval_token"])["status"], "cancelled")
        result = svc.create_ticket("P-101", "Contrôle", "Description", draft["approval_token"])
        self.assertEqual(result["status"], "refused")

    def test_mcp_tool_layer(self) -> None:
        svc = service()
        mcp_tools.set_service(svc)
        self.assertEqual(mcp_tools.get_open_tickets("P-101")["status"], "ok")
        draft = mcp_tools.prepare_ticket("P-101", "Titre", "Description")
        result = mcp_tools.create_ticket(
            "P-101", "Titre", "Description", draft["approval_token"]
        )
        self.assertEqual(result["status"], "ok")
        mcp_tools.set_service(None)


class WorkflowTests(unittest.TestCase):
    def make_graph(self):
        svc = service()
        client = MaintenanceMCPClient(user="tech-demo", mode="memory", service=svc)
        return build_graph(client), svc

    def test_approval_then_creation(self) -> None:
        graph, _ = self.make_graph()
        config = {"configurable": {"thread_id": uuid.uuid4().hex}}
        question = "Le voyant orange sur P-101, consulte l'historique et prépare un ticket."
        state = graph.invoke({"question": question, "user": "tech-demo"}, config)
        self.assertTrue(state.get("__interrupt__"))
        self.assertEqual(state["history"]["status"], "ok")
        self.assertTrue(state["approval_token"])
        final = graph.invoke(Command(resume={"approved": True, "user": "tech-demo"}), config)
        self.assertEqual(final["result"]["ticket"]["status"], "ok")
        self.assertEqual(final["result"]["ticket"]["ticket"]["equipment_id"], "P-101")

    def test_refusal_never_creates(self) -> None:
        graph, svc = self.make_graph()
        config = {"configurable": {"thread_id": uuid.uuid4().hex}}
        question = "Voyant orange sur P-101, prépare un ticket."
        state = graph.invoke({"question": question, "user": "tech-demo"}, config)
        token = state["approval_token"]
        final = graph.invoke(Command(resume={"approved": False, "user": "tech-demo"}), config)
        self.assertEqual(final["result"]["ticket"]["status"], "cancelled")
        created = svc.create_ticket(
            "P-101", state["draft"]["title"], state["draft"]["description"], token
        )
        self.assertEqual(created["status"], "refused")

    def test_unauthorized_equipment_stops_before_draft(self) -> None:
        graph, _ = self.make_graph()
        config = {"configurable": {"thread_id": uuid.uuid4().hex}}
        state = graph.invoke(
            {"question": "Prépare un ticket pour P-999.", "user": "tech-demo"}, config
        )
        self.assertFalse(state.get("__interrupt__"))
        self.assertEqual(state["result"]["equipment_id"], "P-999")
        self.assertFalse(state["result"]["draft"])


@unittest.skipUnless(os.getenv("MAINTIDOC_TEST_STDIO") == "1", "test MCP stdio (optionnel)")
class StdioTests(unittest.TestCase):
    def test_stdio_roundtrip(self) -> None:
        client = MaintenanceMCPClient(user="tech-demo", mode="stdio")
        self.assertIn("create_ticket", __import__("asyncio").run(client.list_tools()))
        self.assertEqual(client.history("P-101")["status"], "ok")


if __name__ == "__main__":
    unittest.main()
