#!/usr/bin/env python3
"""Script que j'utilise pour construire l'index sans lancer l'interface.

Usage :
    python build_index.py
    python build_index.py --question "Que décrit l'article ?"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Sur Windows la console est en cp1252 et elle plante sur les "ﬁ" du PDF.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from maintidoc.config import get_settings
from maintidoc.indexer import build_index, get_context
from maintidoc.rag import retrieve


def main() -> None:
    parser = argparse.ArgumentParser(description="Indexation PDF pour MAINTiDOC")
    parser.add_argument("--pdf", type=Path, default=None, help="Chemin du PDF à indexer")
    parser.add_argument("--question", default=None, help="Question de test après indexation")
    parser.add_argument("--backend", choices=["auto", "pgvector", "chroma", "memory"], default=None)
    args = parser.parse_args()

    settings = get_settings()
    if args.backend:
        settings.store_backend = args.backend
    manifest = build_index(settings, args.pdf)
    print("\n=== Index construit ===")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))

    if args.question:
        ctx = get_context(settings)
        if ctx:
            print("\n=== Récupération ===")
            for hit in retrieve(args.question, ctx):
                print(f"[{hit.metadata.get('_rank')}] {hit.label} (score {hit.score:.3f})")
                print("   ", hit.content[:240].replace("\n", " "), "…")


if __name__ == "__main__":
    main()
