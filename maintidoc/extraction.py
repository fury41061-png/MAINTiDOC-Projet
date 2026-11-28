"""Lire le PDF et sortir du texte, des tableaux et des images.

Au début je laissais LlamaIndex lire le PDF directement avec SimpleDirectoryReader.
 grosse erreur : ça ressortait des bouts d'objets PDF et des numéros de xref au lieu
du texte. Du coup PyMuPDF lit le vrai contenu, et LlamaIndex sert juste à découper
les passages avec SentenceSplitter. pypdf reste en secours si PyMuPDF n'est pas là.
"""

from __future__ import annotations

import re
from pathlib import Path

from .config import Settings
from .utils import Element, clean_text, file_hash


def chunk_text(text: str, size: int = 600, overlap: int = 80) -> list[str]:
    """Découpage simple, utilisé seulement si PyMuPDF n'est pas installé.

    J'essaie de couper sur un espace pour ne pas casser les mots au milieu.
    """
    text = clean_text(text)
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    step = max(1, size - overlap)
    while start < len(text):
        end = min(start + size, len(text))
        window = text[start:end]
        if end < len(text):
            last_space = window.rfind(" ")
            if last_space > size // 2:
                window = window[:last_space]
        window = window.strip()
        if window:
            chunks.append(window)
        if end >= len(text):
            break
        start += step
    return chunks


def _caption_from_page(page, rect, page_text: str) -> str:
    """Cherche une légende autour de l'image.

    Je regarde les blocs de texte juste au-dessus ou en dessous, et les lignes
    qui commencent par "Figure" ou "Tableau". Si rien n'est trouvé, je mets
    juste "image extraite de la page X" — au moins c'est honnête.
    """
    candidates: list[str] = []
    try:
        for block in page.get_text("blocks"):
            x0, y0, x1, y1, block_text, *_ = block
            if rect is None:
                continue
            # bloc situé juste au-dessus ou au-dessous de l'image
            if abs(y1 - rect.y0) < 90 or abs(y0 - rect.y1) < 90:
                candidate = clean_text(block_text)
                if candidate:
                    candidates.append(candidate)
    except Exception:
        pass

    for line in page_text.splitlines():
        if re.match(r"\s*(figure|fig\.|tableau|table|image)\s*\d", line, re.IGNORECASE):
            candidates.append(clean_text(line))

    if candidates:
        return truncate_words(sorted(set(candidates), key=len)[0], 40)
    return ""


def truncate_words(text: str, n: int) -> str:
    words = text.split()
    return " ".join(words[:n])


def _save_image(doc, xref: int, page_no: int, image_dir: Path) -> str | None:
    try:
        info = doc.extract_image(xref)
        ext = info.get("ext", "png")
        path = image_dir / f"page_{page_no:03d}_img_{xref}.{ext}"
        path.write_bytes(info["image"])
        return str(path)
    except Exception:
        return None


def _table_to_text(rows: list[list[str | None]], page_no: int, index: int) -> str:
    lines = [f"Tableau {index} (page {page_no}) :"]
    for i, row in enumerate(rows):
        cells = [str(c).replace("\n", " ") if c is not None else "" for c in row]
        lines.append("| " + " | ".join(cells) + " |")
        if i == 0 and cells:
            lines.append("|" + "|".join(["---"] * len(cells)) + "|")
    return "\n".join(lines)


def extract_with_pymupdf(
    pdf_path: Path,
    settings: Settings,
    include_text: bool = True,
) -> list[Element]:
    """Le vrai travail d'extraction, page par page."""
    import pymupdf as fitz  # PyMuPDF

    doc_id = file_hash(pdf_path)
    source = pdf_path.name
    elements: list[Element] = []
    settings.ensure_dirs()

    with fitz.open(str(pdf_path)) as doc:
        for page_no, page in enumerate(doc, start=1):
            page_text = clean_text(page.get_text("text", sort=True))

            # Texte : je garde l'ordre de lecture du PDF.
            if include_text:
                for i, chunk in enumerate(chunk_text(page_text, settings.chunk_size, settings.chunk_overlap)):
                    elements.append(Element(
                        id=f"{doc_id}_p{page_no:03d}_t{i:03d}",
                        doc_id=doc_id, source=source, page=page_no, type="texte", text=chunk,
                        metadata={"access": settings.default_access_level},
                    ))

            # Tableaux : find_tables() sort des listes de lignes, je les mets en markdown.
            try:
                tables = list(page.find_tables())
            except Exception:
                tables = []
            for t_idx, table in enumerate(tables, start=1):
                try:
                    rows = table.extract()
                    text = _table_to_text(rows, page_no, t_idx)
                    if len(text.strip()) > 20:
                        elements.append(Element(
                            id=f"{doc_id}_p{page_no:03d}_tab{t_idx:02d}",
                            doc_id=doc_id, source=source, page=page_no, type="tableau", text=text,
                            metadata={"access": settings.default_access_level, "table_index": t_idx},
                        ))
                except Exception:
                    continue

            # Images : get_images(full=True) renvoie des tuples.
            # Le xref est en [0], la largeur en [2] et la hauteur en [3] —
            # j'ai perdu 10 min parce que je croyais que c'était des dicts.
            seen: set[int] = set()
            for img_index, info in enumerate(page.get_images(full=True), start=1):
                xref = info[0]
                if xref in seen:
                    continue
                seen.add(xref)
                path = _save_image(doc, xref, page_no, settings.image_dir)
                if not path:
                    continue
                rects = page.get_image_rects(xref)
                caption = _caption_from_page(page, rects[0] if rects else None, page_text)
                description = caption or f"Image extraite de la page {page_no} du document {source}."
                elements.append(Element(
                    id=f"{doc_id}_p{page_no:03d}_im{img_index:02d}",
                    doc_id=doc_id, source=source, page=page_no, type="image", text=description,
                    metadata={
                        "access": settings.default_access_level,
                        "caption": caption,
                        "xref": xref,
                        "width": info[2] if len(info) > 2 else None,
                        "height": info[3] if len(info) > 3 else None,
                    },
                    image_path=path,
                ))
    return elements


def rechunk_with_llamaindex(text_elements: list[Element], settings: Settings) -> list[Element] | None:
    """Découpe le texte déjà extrait avec SentenceSplitter.

    Je donne un Document par page pour garder le numéro de page dans les métadonnées.
    C'est plus simple que de demander à LlamaIndex de relire le PDF.
    """
    try:
        from llama_index.core import Document
        from llama_index.core.node_parser import SentenceSplitter
    except ImportError:
        return None

    by_page: dict[int, list[str]] = {}
    for element in text_elements:
        by_page.setdefault(element.page, []).append(element.text)
    if not by_page:
        return None
    example = text_elements[0]

    splitter = SentenceSplitter(chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap)
    rebuilt: list[Element] = []
    for page, chunks in by_page.items():
        doc = Document(text="\n\n".join(chunks))
        try:
            nodes = splitter.get_nodes_from_documents([doc], show_progress=False)
        except Exception:
            return None
        for i, node in enumerate(nodes):
            text = clean_text(node.get_content())
            if not text:
                continue
            rebuilt.append(Element(
                id=f"{example.doc_id}_li_p{page:03d}_t{i:03d}",
                doc_id=example.doc_id, source=example.source, page=page, type="texte", text=text,
                metadata={"access": settings.default_access_level, "parser": "llamaindex"},
            ))
    return rebuilt or None


def extract_with_pypdf(pdf_path: Path, settings: Settings) -> list[Element]:
    """Secours si PyMuPDF manque. Pas de tableaux ni d'images dans ce cas."""
    from pypdf import PdfReader

    doc_id = file_hash(pdf_path)
    source = pdf_path.name
    reader = PdfReader(str(pdf_path))
    elements: list[Element] = []
    for page_no, page in enumerate(reader.pages, start=1):
        for i, chunk in enumerate(chunk_text(page.extract_text() or "", settings.chunk_size, settings.chunk_overlap)):
            elements.append(Element(
                id=f"{doc_id}_p{page_no:03d}_t{i:03d}",
                doc_id=doc_id, source=source, page=page_no, type="texte", text=chunk,
                metadata={"access": settings.default_access_level, "parser": "pypdf"},
            ))
    return elements


def extract_elements(pdf_path: Path, settings: Settings) -> list[Element]:
    """Point d'entrée unique appelé par l'indexeur."""
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF introuvable : {pdf_path}")

    try:
        import pymupdf  # noqa: F401
        elements = extract_with_pymupdf(pdf_path, settings, include_text=True)
    except ImportError:
        elements = extract_with_pypdf(pdf_path, settings)

    if settings.use_llamaindex:
        text_elements = [e for e in elements if e.type == "texte"]
        rebuilt = rechunk_with_llamaindex(text_elements, settings)
        if rebuilt:
            elements = rebuilt + [e for e in elements if e.type != "texte"]

    return elements
