"""Monte l'index : extraction -> embeddings -> base vectorielle.

C'est le fichier que `build_index.py` appelle. Il écrit aussi un manifest.json
avec les infos utiles (combien de passages, quelle base, quel modèle...).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import Settings, get_settings
from .embeddings import CLIPEmbedder, TextEmbedder, UnavailableCLIP, build_embedders
from .extraction import extract_elements
from .images import describe_image
from .store import BaseStore, get_store
from .utils import Element, file_hash, read_json, write_json


@dataclass
class IndexContext:
    """Tout ce qu'il faut pour faire une recherche, gardé en mémoire."""

    store: BaseStore
    text_embedder: TextEmbedder
    clip: CLIPEmbedder | UnavailableCLIP
    use_clip: bool
    manifest: dict[str, Any]
    settings: Settings

    def embed_query(self, text: str) -> list[float]:
        if self.use_clip and self.clip.available:
            return self.clip.embed_text([text])[0]
        return self.text_embedder.embed_one(text)

    def where(self, extra: dict | None = None) -> dict | None:
        """Filtre imposé : uniquement le document actif, plus le filtre éventuel."""
        filtre = {"doc_id": self.manifest["doc_id"]}
        if extra:
            filtre.update(extra)
        return filtre


_CONTEXT_CACHE: dict[tuple, IndexContext] = {}
_CONTEXT_LOCK = threading.Lock()


def _cache_key(settings: Settings) -> tuple:
    return (
        str(settings.pdf_path), str(settings.index_dir), settings.store_backend,
        settings.pgvector_dsn, settings.embed_model, settings.clip_model,
        settings.use_clip,
    )


def get_context(settings: Settings | None = None) -> IndexContext | None:
    """Récupère l'index déjà construit. Renvoie None s'il n'y en a pas."""
    settings = settings or get_settings()
    manifest_path = settings.index_dir / "manifest.json"
    if not manifest_path.exists():
        return None
    key = _cache_key(settings)
    if key in _CONTEXT_CACHE:
        return _CONTEXT_CACHE[key]

    # Le pré-chauffage et la première question peuvent arriver en même temps :
    # on verrouille pour ne charger les modèles qu'une seule fois.
    with _CONTEXT_LOCK:
        if key in _CONTEXT_CACHE:
            return _CONTEXT_CACHE[key]
        manifest = read_json(manifest_path)
        dim = int(manifest["dim"])
        use_clip = bool(manifest["use_clip"])
        text_embedder, clip = build_embedders(settings)
        if use_clip and not clip.available:
            # L'index a été fait avec CLIP, je ne peux pas le lire avec un autre modèle.
            return None
        store = get_store(settings, dim)
        ctx = IndexContext(store, text_embedder, clip, use_clip, manifest, settings)
        _CONTEXT_CACHE[key] = ctx
        return ctx


def build_index(settings: Settings | None = None, pdf_path: Path | None = None) -> dict[str, Any]:
    """Extrait le PDF, calcule les vecteurs et remplit la base."""
    settings = settings or get_settings()
    if pdf_path is not None:
        settings.pdf_path = Path(pdf_path)
    settings.ensure_dirs()

    text_embedder, clip = build_embedders(settings)
    use_clip = clip.available
    dim = clip.dim if use_clip else text_embedder.dim
    store = get_store(settings, dim)

    elements: list[Element] = extract_elements(settings.pdf_path, settings)

    # Je remplace la description courte par celle du VLM si elle est dispo.
    for element in elements:
        if element.type == "image":
            element.text = describe_image(element, settings)

    records: list[dict[str, Any]] = []
    if use_clip:
        text_elements = [e for e in elements if e.type != "image"]
        image_elements = [e for e in elements if e.type == "image"]
        if text_elements:
            vectors = clip.embed_text([e.text for e in text_elements])
            records.extend(e.to_record(vec) for e, vec in zip(text_elements, vectors))
        for element in image_elements:
            try:
                vec = clip.embed_image(element.image_path)
            except Exception:
                vec = clip.embed_text([element.text])[0]
            records.extend([element.to_record(vec)])
    else:
        vectors = text_embedder.embed([e.text for e in elements])
        records = [e.to_record(vec) for e, vec in zip(elements, vectors)]

    doc_id = file_hash(settings.pdf_path)
    store.delete_by_doc(doc_id)
    store.upsert(records)

    manifest = {
        "pdf": settings.pdf_path.name,
        "doc_id": doc_id,
        "dim": dim,
        "use_clip": use_clip,
        "embed_model": settings.embed_model,
        "clip_model": settings.clip_model if use_clip else None,
        "backend": store.backend_name,
        "text_chunks": sum(1 for e in elements if e.type == "texte"),
        "tables": sum(1 for e in elements if e.type == "tableau"),
        "images": sum(1 for e in elements if e.type == "image"),
        "total": len(records),
        "vlm_model": settings.vlm_model,
    }
    write_json(settings.index_dir / "manifest.json", manifest)

    _CONTEXT_CACHE.pop(_cache_key(settings), None)
    return manifest


def index_exists(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return (settings.index_dir / "manifest.json").exists()
