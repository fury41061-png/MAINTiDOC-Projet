"""L'interface Streamlit.

C'est la partie que je montre en démo : on charge un PDF, on construit l'index,
on pose une question, et on voit la réponse avec ses sources.

Lancement : streamlit run app.py
"""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from maintidoc.agent import MaintiDocAgent
from maintidoc.config import get_settings
from maintidoc.images import describe_with_vlm, find_similar_images
from maintidoc.indexer import build_index, get_context
from maintidoc.rag import NO_ANSWER, rag_answer
from maintidoc.utils import SearchHit, truncate

st.set_page_config(page_title="MAINTiDOC — Assistant maintenance", page_icon="🧰", layout="wide")

# Le contexte d'index est gardé en cache dans indexer.py, donc pas besoin de
# recharge les modèles à chaque fois que Streamlit relance le script.

SETTINGS = get_settings()
SETTINGS.ensure_dirs()

st.title("🧰 MAINTiDOC")
st.caption("Assistant documentaire multimodal pour techniciens de maintenance — projet intégrateur, Partie 1.")

# ------------------------------------------------------------------ Sidebar
st.sidebar.header("Corpus documentaire")
uploaded = st.sidebar.file_uploader("Choisir un PDF", type=["pdf"])
if uploaded is not None:
    target = SETTINGS.data_dir / "uploaded.pdf"
    target.write_bytes(uploaded.getvalue())
    active_pdf = target
else:
    active_pdf = SETTINGS.pdf_path

st.sidebar.write(f"**Document actif :** `{active_pdf.name}`")

if st.sidebar.button("🔨 Construire / reconstruire l'index", use_container_width=True):
    with st.spinner("Extraction, embeddings et indexation en cours…"):
        try:
            manifest = build_index(SETTINGS, active_pdf)
            st.cache_resource.clear()
            st.sidebar.success(f"Index prêt : {manifest['total']} passages ({manifest['backend']}).")
        except Exception as exc:
            st.sidebar.error(f"Échec de l'indexation : {exc}")

ctx = get_context(SETTINGS)
if ctx:
    st.sidebar.caption(
        f"Index : **{ctx.manifest['backend']}** · {ctx.manifest['total']} passages · "
        f"{'CLIP' if ctx.use_clip else 'embeddings texte'}"
    )
else:
    st.sidebar.warning("Aucun index. Cliquez sur « Construire l'index ».")

st.sidebar.header("Paramètres")
mode = st.sidebar.radio("Mode de réponse", ["Agent (LangChain)", "RAG direct"])
top_k = st.sidebar.slider("Passages récupérés", 1, 10, SETTINGS.top_k)
filter_type = st.sidebar.selectbox("Filtrer le type", ["Tous", "texte", "tableau", "image"])
st.sidebar.caption(f"Modèle : `{SETTINGS.ollama_model}` · Ollama : `{SETTINGS.ollama_host}`")

where = None if filter_type == "Tous" else {"type": filter_type}

# ------------------------------------------------------------------ Tabs
tab_qa, tab_img, tab_corpus = st.tabs(["💬 Question-réponse", "🖼️ Analyse d'image", "📚 Corpus & index"])


def show_sources(sources) -> None:
    if not sources:
        return
    st.markdown("##### Sources consultées")
    for item in sources:
        # Les sources passent par session_state, donc elles reviennent sous forme
        # de dicts. Je les remets en SearchHit pour garder les mêmes attributs.
        hit = item if isinstance(item, SearchHit) else SearchHit(
            id=item["id"], content=item["content"], metadata=item["metadata"], score=item["score"]
        )
        label = f"{hit.ref} {hit.label} · similarité {hit.score:.3f}"
        with st.expander(label):
            st.write(hit.content)
            image_path = hit.metadata.get("image_path")
            if image_path and Path(image_path).exists():
                st.image(image_path, caption=f"Image — {hit.label}")


def init_history() -> None:
    if "messages" not in st.session_state:
        st.session_state.messages = []


# -------------------- Tab 1 : QA --------------------
with tab_qa:
    init_history()
    if not ctx:
        st.info("Construisez d'abord l'index depuis la barre latérale.")
    else:
        for msg in st.session_state.messages:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg["role"] == "assistant":
                    show_sources(msg.get("sources", []))

        question = st.chat_input("Posez votre question technique…")
        if question:
            with st.chat_message("user"):
                st.markdown(question)
            st.session_state.messages.append({"role": "user", "content": question})

            with st.chat_message("assistant"):
                with st.spinner("Recherche et génération…"):
                    if mode.startswith("Agent"):
                        agent = MaintiDocAgent(ctx)
                        result = agent.run(question)
                        answer = result["answer"]
                        sources = result["sources"]
                        if result["tool_calls"]:
                            st.caption("Outils utilisés : " + ", ".join(
                                c.get("tool", "?") for c in result["tool_calls"]
                            ))
                    else:
                        result = rag_answer(
                            question, ctx, top_k=top_k, where=where,
                            history=[
                                {"role": m["role"], "content": m["content"]}
                                for m in st.session_state.messages[:-1]
                            ],
                        )
                        answer = result["answer"]
                        sources = result["sources"]
                st.markdown(answer)
                show_sources(sources)
            st.session_state.messages.append({
                "role": "assistant", "content": answer,
                "sources": [{"id": h.id, "content": h.content, "metadata": h.metadata, "score": h.score} for h in sources],
            })


# -------------------- Tab 2 : Analyse d'image --------------------
with tab_img:
    st.markdown("Déposez une photographie de panneau/équipement : le système la décrit (VLM si disponible) "
                "et recherche les images similaires dans le corpus.")
    image_file = st.file_uploader("Photographie à analyser", type=["png", "jpg", "jpeg"], key="img_upload")
    if image_file and ctx:
        img_path = SETTINGS.data_dir / "uploaded_image" + Path(image_file.name).suffix
        img_path.write_bytes(image_file.getvalue())
        col1, col2 = st.columns(2)
        with col1:
            st.image(str(img_path), caption="Photo transmise")
            with st.spinner("Description…"):
                description = describe_with_vlm(img_path, SETTINGS) or (
                    "Pas de VLM configuré (VLM_MODEL). La recherche utilise la similarité CLIP directe."
                )
            st.markdown("**Description :** " + description)
        with col2:
            with st.spinner("Recherche d'images similaires…"):
                hits = find_similar_images(img_path, ctx.store, ctx.clip, ctx.text_embedder, SETTINGS, top_k=top_k)
            if hits:
                for hit in hits:
                    st.markdown(f"{hit.ref} **{hit.label}** · {hit.score:.3f}")
                    st.caption(truncate(hit.content, 200))
                    image_path = hit.metadata.get("image_path")
                    if image_path and Path(image_path).exists():
                        st.image(image_path, width=260)
            else:
                st.info("Aucune image indexée. Construisez l'index avec un PDF contenant des figures.")
    elif not ctx:
        st.info("Construisez d'abord l'index.")


# -------------------- Tab 3 : Corpus --------------------
with tab_corpus:
    if ctx:
        st.subheader("Index construit")
        st.json(ctx.manifest)
        st.subheader("Échantillons par type")
        for type_ in ["texte", "tableau", "image"]:
            with st.expander(f"Type : {type_}"):
                hits = ctx.store.query(ctx.embed_query("maintenance procédure équipement"), top_k=3, where={"type": type_})
                if not hits:
                    st.write("Aucun élément.")
                for hit in hits:
                    st.markdown(f"**p.{hit.metadata.get('page')}** — {truncate(hit.content, 350)}")
    else:
        st.info("Aucun index pour le moment.")

st.sidebar.markdown("---")
st.sidebar.caption("MAINTiDOC v1.0 — aucun pilotage d'équipement, validation humaine requise pour tout ticket.")
