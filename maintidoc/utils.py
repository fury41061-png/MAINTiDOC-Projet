"""Petits types et fonctions utilisés un peu partout.

Je les ai mis là au lieu de les répéter dans chaque module.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Element:
    """Un passage indexable extrait d'un PDF (texte, tableau ou image)."""

    id: str
    doc_id: str
    source: str
    page: int
    type: str                      # "texte" | "tableau" | "image"
    text: str                      # contenu textuel / description / tableau
    metadata: dict[str, Any] = field(default_factory=dict)
    image_path: str | None = None

    def to_record(self, embedding: list[float]) -> dict[str, Any]:
        meta = {
            "doc_id": self.doc_id,
            "source": self.source,
            "page": self.page,
            "type": self.type,
            **self.metadata,
        }
        if self.image_path:
            meta["image_path"] = self.image_path
        return {"id": self.id, "content": self.text, "embedding": embedding, "metadata": meta}


@dataclass
class SearchHit:
    id: str
    content: str
    metadata: dict[str, Any]
    score: float

    @property
    def ref(self) -> str:
        return f"[S{self.metadata.get('_rank', '?')}]"

    @property
    def label(self) -> str:
        return f"{self.metadata.get('source', '?')} — p.{self.metadata.get('page', '?')} ({self.metadata.get('type', '?')})"


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()[:16]


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "_", text.lower()).strip("_")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def truncate(text: str, limit: int = 400) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "…"
