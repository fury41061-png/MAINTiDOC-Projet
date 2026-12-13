"""Serveur MCP de démonstration du service de maintenance.

Lancement autonome (stdio, utilisé par le client) :
    python -m maintidoc.mcp_server

Lancement HTTP pour un client externe :
    python -m maintidoc.mcp_server --transport streamable-http --port 23000

L'identité de l'appelant est fixée côté serveur par ``MAINTIDOC_USER`` (ou ``--user``) :
le client ne peut pas choisir son propre rôle en passant un argument d'outil.
"""

from __future__ import annotations

import argparse
import os

from .maintenance import MaintenanceService
from .mcp_tools import TOOLS, set_service

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as Server  # type: ignore[no-redef]

MCP_AVAILABLE = True


def build_server(user: str | None = None):
    """Construit le serveur et enregistre les cinq outils."""
    if user:
        os.environ["MAINTIDOC_USER"] = user
        set_service(MaintenanceService(user=user))
    server = Server(
        name="maintidoc-maintenance",
        description="Historique et tickets de maintenance, avec approbation humaine obligatoire.",
    )
    for tool in TOOLS:
        server.tool()(tool)
    return server


server = build_server()


def main() -> None:
    parser = argparse.ArgumentParser(description="Serveur MCP MAINTiDOC (étape 3)")
    parser.add_argument("--transport", default="stdio", choices=["stdio", "streamable-http", "sse"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=23000)
    parser.add_argument("--user", default=None, help="Identité applicative de la session")
    args = parser.parse_args()

    srv = build_server(args.user) if args.user else server
    kwargs = {"host": args.host, "port": args.port} if args.transport != "stdio" else {}
    srv.run(transport=args.transport, **kwargs)


if __name__ == "__main__":
    main()
