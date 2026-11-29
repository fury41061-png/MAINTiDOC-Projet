"""Les embeddings. Tout tourne en local, pas d'API externe.

Deux modèles : Sentence-Transformers pour le texte, CLIP pour les images.
Je normalise tous les vecteurs, comme ça la similarité cosinus marche direct.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .config import Settings


def _normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.clip(norms, 1e-12, None)


def _features(output):
    """Version 4 : un tenseur. Version 5 : un objet avec .pooler_output.

    J'ai mis ça après une erreur `BaseModelOutputWithPooling has no attribute float`.
    """
    if hasattr(output, "pooler_output"):
        return output.pooler_output
    return output


class TextEmbedder:
    """Embeddings de texte. Le modèle choisi est multilingue, donc il gère le français."""

    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self._model = SentenceTransformer(model_name)
        dim_fn = getattr(self._model, "get_embedding_dimension", None) or self._model.get_sentence_embedding_dimension
        self.dim = int(dim_fn() or 384)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._model.encode(
            texts, batch_size=32, convert_to_numpy=True, show_progress_bar=False, normalize_embeddings=True
        )
        return _normalize(np.asarray(vectors, dtype=np.float32)).tolist()

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


class CLIPEmbedder:
    """CLIP, pour mettre texte et images dans le même espace.

    C'est ce qui permet de chercher une image avec une phrase, et inversement.
    Attention par contre : CLIP coupe à 77 tokens, d'où les petits passages.
    """

    def __init__(self, model_name: str):
        import torch
        from transformers import CLIPModel, CLIPProcessor

        self.model_name = model_name
        self._torch = torch
        self._model = CLIPModel.from_pretrained(model_name)
        self._processor = CLIPProcessor.from_pretrained(model_name)
        self._model.eval()
        self.dim = int(self._model.config.projection_dim)

    @property
    def available(self) -> bool:
        return True

    def embed_text(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        inputs = self._processor(text=texts, return_tensors="pt", padding=True, truncation=True, max_length=77)
        with self._torch.inference_mode():
            vec = _features(self._model.get_text_features(**inputs))
        return _normalize(vec.float().cpu().numpy()).tolist()

    def embed_image(self, path: str | Path) -> list[float]:
        from PIL import Image

        image = Image.open(path).convert("RGB")
        inputs = self._processor(images=image, return_tensors="pt")
        with self._torch.inference_mode():
            vec = _features(self._model.get_image_features(**inputs))
        return _normalize(vec.float().cpu().numpy())[0].tolist()


class UnavailableCLIP:
    """Si CLIP n'est pas dispo, je ne plante pas : je passe sur les embeddings texte."""

    available = False
    dim = 0

    def __init__(self, reason: str):
        self.reason = reason

    def embed_text(self, texts: list[str]) -> list[list[float]]:
        return []

    def embed_image(self, path: str | Path) -> list[float]:
        return []


class LazyTextEmbedder:
    """Charge Sentence-Transformers seulement si on en a vraiment besoin.

    Quand CLIP est disponible, les requêtes sont encodées par CLIP : inutile de
    perdre du temps à charger un second modèle au démarrage.
    """

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None
        self.dim = 384

    def _get(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
            dim_fn = getattr(self._model, "get_embedding_dimension", None) or self._model.get_sentence_embedding_dimension
            self.dim = int(dim_fn() or 384)
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._get().encode(
            texts, batch_size=32, convert_to_numpy=True, show_progress_bar=False, normalize_embeddings=True
        )
        return _normalize(np.asarray(vectors, dtype=np.float32)).tolist()

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


def build_embedders(settings: Settings, lazy_text: bool = True) -> tuple[TextEmbedder | LazyTextEmbedder, CLIPEmbedder | UnavailableCLIP]:
    clip = UnavailableCLIP("CLIP désactivé")
    if settings.use_clip:
        try:
            clip = CLIPEmbedder(settings.clip_model)
        except Exception as exc:  # modèle pas téléchargé ou pas de réseau
            clip = UnavailableCLIP(f"CLIP indisponible ({type(exc).__name__} : {exc})")

    # Si CLIP marche, on ne charge pas Sentence-Transformers tout de suite.
    text = LazyTextEmbedder(settings.embed_model) if (clip.available and lazy_text) else TextEmbedder(settings.embed_model)
    return text, clip
