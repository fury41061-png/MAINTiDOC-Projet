"""Toute la config est ici, lue depuis le .env.

Comme ça je n'ai pas de mot de passe ou de chemin écrit en dur dans le reste du code,
et je peux changer de modèle sans toucher aux autres fichiers.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Les modèles sont déjà en cache sur cette machine : éviter l'aller-retour vers
# Hugging Face au premier chargement (de ~100 s à ~25 s).
if not os.getenv("HF_HUB_OFFLINE"):
    hf_cache = Path.home() / ".cache" / "huggingface" / "hub"
    if hf_cache.exists():
        cached = {p.name for p in hf_cache.iterdir()}
        if any("clip-vit-base-patch32" in n for n in cached) and any(
            "paraphrase-multilingual-MiniLM-L12-v2" in n for n in cached
        ):
            os.environ["HF_HUB_OFFLINE"] = "1"


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    """Tous les paramètres sont surchargeables par variables d'environnement."""

    # --- Le corpus -----------------------------------------------------
    pdf_path: Path = field(default_factory=lambda: Path(os.getenv(
        "PDF_PATH", str(ROOT / "attention is all you need.pdf")
    )))
    data_dir: Path = field(default_factory=lambda: Path(os.getenv(
        "DATA_DIR", str(ROOT / "data")
    )))
    use_llamaindex: bool = field(default_factory=lambda: _bool("USE_LLAMAINDEX", True))
    chunk_size: int = field(default_factory=lambda: _int("CHUNK_SIZE", 60))
    chunk_overlap: int = field(default_factory=lambda: _int("CHUNK_OVERLAP", 10))

    # --- Embeddings (tout est local) ------------------------------------
    embed_model: str = field(default_factory=lambda: os.getenv(
        "EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    ))
    use_clip: bool = field(default_factory=lambda: _bool("USE_CLIP", True))
    clip_model: str = field(default_factory=lambda: os.getenv(
        "CLIP_MODEL", "openai/clip-vit-base-patch32"
    ))

    # --- Base vectorielle -----------------------------------------------
    # auto | pgvector | chroma | memory
    # "auto" essaie PGVector d'abord, puis Chroma, puis le stockage local.
    store_backend: str = field(default_factory=lambda: os.getenv("STORE_BACKEND", "auto").lower())
    pgvector_dsn: str | None = field(default_factory=lambda: os.getenv("PGVECTOR_DSN") or None)
    chroma_path: Path = field(default_factory=lambda: Path(os.getenv(
        "CHROMA_PATH", str(ROOT / "data" / "chroma")
    )))

    # --- Génération / Ollama -------------------------------------------
    ollama_host: str = field(default_factory=lambda: os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    # qwen3:1.7b, c'est celui que j'avais déjà en local. Je n'ai pas vu
    # l'intérêt de télécharger un modèle plus gros pour cette partie.
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "qwen3:1.7b"))
    vlm_model: str | None = field(default_factory=lambda: os.getenv("VLM_MODEL") or None)
    temperature: float = field(default_factory=lambda: float(os.getenv("TEMPERATURE", "0.1")))

    # --- Recherche ------------------------------------------------------
    top_k: int = field(default_factory=lambda: _int("TOP_K", 3))
    max_images: int = field(default_factory=lambda: _int("MAX_IMAGES", 3))

    # --- Droits d'accès ------------------------------------------------
    # Juste une métadonnée pour l'instant. Le vrai filtrage viendra plus tard.
    default_access_level: str = field(default_factory=lambda: os.getenv("DEFAULT_ACCESS_LEVEL", "public"))

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"

    @property
    def image_dir(self) -> Path:
        return self.data_dir / "images"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.image_dir.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    return Settings()
