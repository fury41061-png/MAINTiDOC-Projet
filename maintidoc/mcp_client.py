"""Client MCP intégré à MAINTiDOC.

Deux modes :

* ``stdio`` : lance ``python -m maintidoc.mcp_server`` comme sous-processus et
  parle au serveur avec le SDK MCP (transport stdio). C'est le vrai client MCP.
* ``memory`` : appelle directement le même :class:`MaintenanceService`, sans
  dépendance au SDK. Pratique pour les tests et quand ``mcp`` n'est pas installé.

``auto`` choisit stdio si le SDK est disponible, sinon memory.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from .config import ROOT
from .maintenance import MaintenanceService

try:
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    MCP_AVAILABLE = True
except ImportError:  # pragma: no cover - dépendance optionnelle
    MCP_AVAILABLE = False


def _extract(result: Any) -> dict[str, Any]:
    """Extrait un dict du résultat MCP (structuredContent ou texte JSON)."""
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text:
            try:
                value = json.loads(text)
            except json.JSONDecodeError:
                return {"status": "ok", "text": text}
            if isinstance(value, dict):
                return value
    return {"status": "error", "reason": "Réponse MCP vide."}


class MaintenanceMCPClient:
    def __init__(
        self,
        user: str | None = None,
        mode: str = "auto",
        service: MaintenanceService | None = None,
    ) -> None:
        self.user = user or os.getenv("MAINTIDOC_USER", "tech-demo")
        self.mode = mode
        if mode == "stdio" and not MCP_AVAILABLE:
            raise RuntimeError("Le SDK 'mcp' est nécessaire pour le mode stdio : pip install mcp")
        self._service = service or MaintenanceService(user=self.user)

    def _local(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        svc = self._service
        if name == "get_equipment_history":
            return svc.equipment_history(args["equipment_id"])
        if name == "get_open_tickets":
            return svc.open_tickets(args["equipment_id"])
        if name == "prepare_ticket":
            return svc.prepare_ticket(args["equipment_id"], args["title"], args["description"])
        if name == "create_ticket":
            return svc.create_ticket(
                args["equipment_id"], args["title"], args["description"], args["approval_token"]
            )
        if name == "cancel_approval":
            return svc.cancel_approval(args["approval_token"])
        raise ValueError(f"Outil MCP inconnu : {name}")

    async def call_tool(self, name: str, **args: Any) -> dict[str, Any]:
        use_stdio = self.mode == "stdio" or (self.mode == "auto" and MCP_AVAILABLE)
        if not use_stdio:
            return self._local(name, args)

        env = dict(os.environ)
        env["MAINTIDOC_USER"] = self.user
        env["PYTHONIOENCODING"] = "utf-8"
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "maintidoc.mcp_server"],
            env=env,
            cwd=str(ROOT),
        )
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments=args)
                return _extract(result)

    def call_sync(self, name: str, **args: Any) -> dict[str, Any]:
        """Petit wrapper synchrone pour Streamlit et les scripts."""
        return asyncio.run(self.call_tool(name, **args))

    # ---- Les trois outils du sujet, plus les deux de gestion du brouillon ----
    def history(self, equipment_id: str) -> dict[str, Any]:
        return self.call_sync("get_equipment_history", equipment_id=equipment_id)

    def open_tickets(self, equipment_id: str) -> dict[str, Any]:
        return self.call_sync("get_open_tickets", equipment_id=equipment_id)

    def prepare_ticket(self, equipment_id: str, title: str, description: str) -> dict[str, Any]:
        return self.call_sync("prepare_ticket", equipment_id=equipment_id, title=title, description=description)

    def create_ticket(
        self, equipment_id: str, title: str, description: str, approval_token: str
    ) -> dict[str, Any]:
        return self.call_sync(
            "create_ticket",
            equipment_id=equipment_id,
            title=title,
            description=description,
            approval_token=approval_token,
        )

    def cancel(self, approval_token: str) -> dict[str, Any]:
        return self.call_sync("cancel_approval", approval_token=approval_token)

    async def list_tools(self) -> list[str]:
        """Découverte des outils côté serveur (démo du protocole)."""
        if self.mode == "memory" or not MCP_AVAILABLE:
            return ["get_equipment_history", "get_open_tickets", "prepare_ticket", "create_ticket", "cancel_approval"]
        env = dict(os.environ)
        env["MAINTIDOC_USER"] = self.user
        env["PYTHONIOENCODING"] = "utf-8"
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "maintidoc.mcp_server"],
            env=env,
            cwd=str(Path(ROOT)),
        )
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                result = await session.list_tools()
                return [tool.name for tool in result.tools]
