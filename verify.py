#!/usr/bin/env python3
"""Petit contrôle rapide avant une démo.

Je l'utilise pour voir en un coup d'oeil si les modules sont là, si l'index
existe et si la recherche renvoie quelque chose.
"""

from __future__ import annotations

import importlib
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

MODULES = [
    "streamlit", "torch", "transformers", "sentence_transformers", "PIL",
    "pymupdf", "llama_index.core", "chromadb", "psycopg", "pgvector",
    "dotenv", "langchain", "langchain_ollama", "ollama",
]


def main() -> None:
    print("=== Dépendances ===")
    for name in MODULES:
        try:
            importlib.import_module(name)
            print(f"  OK      {name}")
        except Exception as exc:
            print(f"  MANQUANT {name} ({exc.__class__.__name__})")

    from maintidoc.config import get_settings
    from maintidoc.indexer import get_context, index_exists

    settings = get_settings()
    print("\n=== Configuration ===")
    print(f"  PDF      : {settings.pdf_path} ({'présent' if settings.pdf_path.exists() else 'ABSENT'})")
    print(f"  backend  : {settings.store_backend}")
    print(f"  Ollama   : {settings.ollama_host} / {settings.ollama_model}")
    print(f"  index    : {'présent' if index_exists(settings) else 'absent (lancer build_index.py)'}")

    ctx = get_context(settings)
    if ctx:
        print("\n=== Index ===")
        print(f"  stockage : {ctx.store.backend_name}, {ctx.store.count()} passages")
        print(f"  encodage : {'CLIP' if ctx.use_clip else 'Sentence-Transformers'}")
        from maintidoc.rag import retrieve
        hits = retrieve("attention mechanism transformer", ctx, top_k=3)
        print("\n=== Récupération de test ===")
        for hit in hits:
            print(f"  [{hit.metadata.get('_rank')}] {hit.label} — {hit.score:.3f}")


if __name__ == "__main__":
    main()
