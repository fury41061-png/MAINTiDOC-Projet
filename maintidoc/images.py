"""Le bloc "multimodal" du projet.

Pour chaque image du PDF je garde une description textuelle. Si un modèle de
vision local est configuré je l'utilise, sinon je me contente de la légende
trouvée dans le PDF. Comme ça les images restent interrogeables même sans VLM.
"""

from __future__ import annotations

from pathlib import Path

from .config import Settings
from .utils import SearchHit, truncate


VLM_PROMPT = """Tu es un assistant technique. Décris cette image en 1 à 2 phrases courtes en français.
Identifie le type de schéma/photo et les éléments visibles (voyants, câbles, étiquettes, valeurs).
Ne devine pas : si tu ne peux pas lire, dis-le. Réponds uniquement par la description."""


def ollama_available(host: str, timeout: float = 2.0) -> bool:
    try:
        import httpx

        response = httpx.get(f"{host.rstrip('/')}/api/tags", timeout=timeout)
        return response.status_code == 200
    except Exception:
        return False


def list_ollama_models(host: str) -> list[str]:
    try:
        import httpx

        data = httpx.get(f"{host.rstrip('/')}/api/tags", timeout=3.0).json()
        return [m.get("name", "") for m in data.get("models", [])]
    except Exception:
        return []


def describe_with_vlm(image_path: str | Path, settings: Settings) -> str | None:
    """Description par un VLM local via Ollama. C'est optionnel.

    Je n'en ai pas configuré sur ma machine, donc le plus souvent cette fonction
    renvoie None et on retombe sur la légende extraite du PDF.
    """
    if not settings.vlm_model:
        return None
    if not ollama_available(settings.ollama_host):
        return None
    try:
        import ollama

        response = ollama.chat(
            model=settings.vlm_model,
            messages=[{
                "role": "user",
                "content": VLM_PROMPT,
                "images": [str(image_path)],
            }],
        )
        content = response.get("message", {}).get("content", "")
        return content.strip() or None
    except Exception:
        return None


def describe_image(element, settings: Settings) -> str:
    """La description qu'on indexe finalement."""
    vlm = describe_with_vlm(element.image_path, settings) if element.image_path else None
    if vlm:
        return f"{element.text} {vlm}".strip()
    return element.text


def find_similar_images(
    image_path: str | Path,
    store,
    clip,
    text_embedder,
    settings: Settings,
    top_k: int | None = None,
    ctx=None,
) -> list[SearchHit]:
    """Chercher des images similaires à partir d'une photo.

    CLIP encode la photo, puis on compare avec les vecteurs indexés.
    Si CLIP n'est pas là, je retombe sur la description textuelle de la photo.
    """
    k = top_k or settings.top_k
    vector = None
    if clip.available:
        try:
            vector = clip.embed_image(image_path)
        except Exception:
            vector = None

    if vector is None:
        # Repli : description VLM de la photo, puis recherche textuelle
        class _Tmp:
            image_path = image_path
            text = "Photographie d'équipement technique."

        description = describe_with_vlm(image_path, settings) or _Tmp.text
        vector = text_embedder.embed_one(description)

    filtre = ctx.where({"type": "image"}) if ctx is not None else {"type": "image"}
    hits = store.query(vector, top_k=k, where=filtre)
    for i, hit in enumerate(hits, start=1):
        hit.metadata["_rank"] = i
    return hits


def format_image_answer(hits: list[SearchHit]) -> str:
    if not hits:
        return "Aucune image similaire trouvée dans le corpus indexé."
    lines = ["Images les plus proches dans le corpus :"]
    for hit in hits:
        lines.append(f"- {hit.ref} {truncate(hit.content, 220)} — {hit.label}")
    return "\n".join(lines)
