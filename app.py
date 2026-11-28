"""Interface Streamlit — MAINTiDOC.

Chat documentaire sourcé, analyse d'image, historique/ticket et corpus.
L'index n'est chargé qu'au moment où on s'en sert : l'interface apparaît tout de suite.

Lancement : streamlit run app.py
"""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st

from maintidoc.config import get_settings
from maintidoc.utils import SearchHit, read_json, truncate

st.set_page_config(page_title="MAINTiDOC — Assistant maintenance", page_icon="🧰", layout="wide")

st.markdown(
    """
    <style>
    :root{--navy:#0d2b48;--blue:#1668a8;--teal:#0f9c98;--muted:#6d8095;
          --line:#e3eaf2;--soft:#f6f9fc;--amber:#c97a1a;}
    .block-container{padding-top:1.2rem;max-width:1280px;}
    .stApp{background:#f6f9fc;}
    h1,h2,h3,h4{color:var(--navy);}
    .card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 16px;
          box-shadow:0 3px 12px rgba(13,43,72,.05);}
    .hd{background:linear-gradient(110deg,#0d2b48,#1668a8 60%,#0f9c98);border-radius:16px;
        padding:18px 24px;color:#fff;display:flex;align-items:center;justify-content:space-between;gap:20px;}
    .hd h1{margin:0;color:#fff;font-size:24px;font-weight:800;}
    .hd p{margin:4px 0 0;color:#dceaf7;font-size:12.5px;}
    .hd .badge{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.3);
        border-radius:999px;padding:5px 11px;font-size:11px;font-weight:700;white-space:nowrap;}
    .kpi{text-align:center;}
    .kpi b{display:block;font-size:22px;color:var(--navy);}
    .kpi span{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.6px;font-weight:700;}
    .sec{font-size:13px;font-weight:800;color:var(--navy);margin:2px 0 8px;}
    .hint{font-size:12px;color:var(--muted);line-height:1.6;}
    .bubble{border:1px solid var(--line);border-radius:14px;padding:11px 15px;margin:9px 0;
        background:#fff;font-size:13px;line-height:1.6;box-shadow:0 2px 8px rgba(13,43,72,.04);}
    .bubble.me{background:#eaf3fc;border-color:#d3e5f6;margin-left:10%;}
    .bubble .who{font-size:10.5px;font-weight:800;color:var(--blue);margin-bottom:5px;}
    .bubble.me .who{color:var(--teal);}
    .src{background:#fff;border:1px solid var(--line);border-left:3px solid var(--blue);
        border-radius:10px;padding:9px 12px;margin:7px 0;}
    .src.image{border-left-color:var(--teal);}
    .src.tableau{border-left-color:var(--amber);}
    .src b{font-size:11.5px;color:var(--navy);}
    .src p{font-size:11.5px;color:#40536a;margin:5px 0 0;line-height:1.5;}
    .pill{display:inline-block;border-radius:999px;padding:1px 8px;font-size:9.5px;font-weight:800;
        background:#e8f1fb;color:var(--blue);margin-right:6px;}
    .pill.image{background:#e2f7f5;color:#0d7f7f;}
    .pill.tableau{background:#fdf0df;color:#a45f12;}
    .ok{color:#0f7b57;font-weight:800;font-size:11.5px;}
    .warn{color:#a85c0e;font-weight:800;font-size:11.5px;}
    .ticket{background:#fffaf0;border:1px dashed var(--amber);border-radius:12px;padding:14px;}
    .step{display:flex;gap:9px;align-items:flex-start;margin:9px 0;font-size:12px;color:#40536a;}
    .step i{display:inline-flex;width:21px;height:21px;flex:0 0 21px;border-radius:50%;background:#e8f1fb;
        color:var(--blue);font-style:normal;font-weight:800;font-size:10px;align-items:center;justify-content:center;}
    .foot{text-align:center;color:var(--muted);font-size:10.5px;margin-top:22px;border-top:1px solid var(--line);padding-top:10px;}
    .stTabs [data-baseweb="tab-list"]{gap:6px;}
    .stTabs [data-baseweb="tab"]{border-radius:9px;padding:8px 14px;font-weight:700;font-size:12px;}
    .stTabs [aria-selected="true"]{background:#e6f0fa;color:var(--navy);}
    .stButton>button{border-radius:9px;font-size:12.5px;font-weight:700;}
    .stButton>button[kind="primary"]{background:linear-gradient(110deg,#1668a8,#0f9c98);border:none;}
    </style>
    """,
    unsafe_allow_html=True,
)

SETTINGS = get_settings()
SETTINGS.ensure_dirs()

st.markdown(
    f"""
    <div class="hd">
      <div><h1>🧰 MAINTiDOC</h1>
      <p>Assistant documentaire multimodal — question sourcée, analyse d'image et ticket validé par un humain.</p></div>
      <div class="badge">Qwen {escape(SETTINGS.ollama_model)} · local</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ Sidebar
with st.sidebar:
    st.subheader("📄 Corpus")
    uploaded = st.file_uploader("Choisir un PDF", type=["pdf"])
    active_pdf = SETTINGS.data_dir / "uploaded.pdf" if uploaded is not None else SETTINGS.pdf_path
    if uploaded is not None:
        active_pdf.write_bytes(uploaded.getvalue())
    st.caption(f"Actif : **{active_pdf.name}**")

    if st.button("🔨 Construire l'index", type="primary", use_container_width=True):
        with st.spinner("Extraction et indexation…"):
            try:
                from maintidoc.indexer import build_index

                manifest = build_index(SETTINGS, active_pdf)
                st.cache_resource.clear()
                st.success(f"{manifest['total']} passages indexés.")
            except Exception as exc:
                st.error(f"Échec : {exc}")

    st.divider()
    st.subheader("⚙️ Réglages")
    mode = st.radio("Mode de réponse", ["Agent (LangChain)", "RAG direct"])
    top_k = st.slider("Passages récupérés", 1, 10, SETTINGS.top_k)
    filter_type = st.selectbox("Filtrer le type", ["Tous", "texte", "tableau", "image"])
    st.caption(f"Modèle : `{SETTINGS.ollama_model}` · `{SETTINGS.ollama_host}`")

    if st.button("🧪 Tester Ollama", use_container_width=True):
        with st.spinner("Appel local…"):
            try:
                import ollama

                answer = ollama.chat(
                    model=SETTINGS.ollama_model,
                    messages=[{"role": "user", "content": "Réponds uniquement par MODELE_OK"}],
                    options={"temperature": 0},
                )
                st.success(answer["message"]["content"][:80])
            except Exception as exc:
                st.error(f"Ollama injoignable : {exc}")

    st.divider()
    st.caption("Aucun pilotage d'équipement · ticket créé seulement après validation humaine.")

where = None if filter_type == "Tous" else {"type": filter_type}

# ------------------------------------------------------------------ Manifeste (sans charger les modèles)
manifest_path = SETTINGS.index_dir / "manifest.json"
manifest = read_json(manifest_path) if manifest_path.exists() else None

if manifest:
    cols = st.columns(4)
    for col, (num, lbl) in zip(cols, [
        (manifest["total"], "passages"), (manifest["text_chunks"], "textes"),
        (manifest["tables"], "tableaux"), (manifest["images"], "images"),
    ]):
        with col:
            st.markdown(f'<div class="card kpi"><b>{num}</b><span>{lbl}</span></div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="card"><span class="ok">● Index prêt</span> · {manifest["backend"]} · '
        f'{"CLIP 512-d" if manifest["use_clip"] else "embeddings texte"} · {escape(str(manifest["pdf"]))}</div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        '<div class="card"><span class="warn">● Aucun index</span> · cliquez sur « Construire l\'index ».</div>',
        unsafe_allow_html=True,
    )


@st.cache_resource(show_spinner="Chargement des modèles…")
def load_context():
    from maintidoc.indexer import get_context

    return get_context(SETTINGS)


def queue_question() -> None:
    """Appelé par le bouton avant la création du champ : on peut vider sa valeur."""
    value = st.session_state.get("chat_box", "").strip()
    if value:
        st.session_state.to_ask = value
        st.session_state.chat_box = ""


# ------------------------------------------------------------------ Onglets
tab_chat, tab_img, tab_ticket, tab_corpus = st.tabs(
    ["💬 Chat", "🖼️ Image", "🎫 Historique & tickets", "📚 Corpus"]
)


def show_sources(sources) -> None:
    if not sources:
        return
    st.markdown('<div class="sec">📎 Sources</div>', unsafe_allow_html=True)
    for rank, item in enumerate(sources, start=1):
        hit = item if isinstance(item, SearchHit) else SearchHit(
            id=item["id"], content=item["content"], metadata=item["metadata"], score=item["score"]
        )
        hit.metadata.setdefault("_rank", rank)
        typ = hit.metadata.get("type", "texte")
        st.markdown(
            f'<div class="src {typ}"><b><span class="pill {typ}">{typ}</span>'
            f'{escape(f"{hit.ref} {hit.label}")} · {hit.score:.3f}</b>'
            f'<p>{escape(truncate(hit.content, 350)).replace(chr(10), "<br>")}</p></div>',
            unsafe_allow_html=True,
        )
        image_path = hit.metadata.get("image_path")
        if image_path and Path(image_path).exists():
            st.image(image_path, caption=hit.label, width=260)


# -------------------- Chat --------------------
with tab_chat:
    left, right = st.columns([3, 1], gap="large")
    with left:
        st.markdown('<div class="sec">Posez votre question</div>', unsafe_allow_html=True)
        if not manifest:
            st.info("Construisez d'abord l'index depuis la barre latérale.")
        else:
            if "messages" not in st.session_state:
                st.session_state.messages = []

            for example in [
                "Que dit le document sur le mécanisme d'attention ?",
                "Quelle est la contribution principale du Transformer ?",
            ]:
                if st.button("💡 " + example, key="ex_" + example[:12]):
                    st.session_state.to_ask = example

            for msg in st.session_state.messages:
                cls = "bubble me" if msg["role"] == "user" else "bubble"
                who = "🧑 Technicien" if msg["role"] == "user" else "🧰 MAINTiDOC"
                st.markdown(
                    f'<div class="{cls}"><div class="who">{who}</div>'
                    f'{escape(msg["content"]).replace(chr(10), "<br>")}</div>',
                    unsafe_allow_html=True,
                )
                if msg["role"] == "assistant":
                    show_sources(msg.get("sources", []))

            question = st.text_input("Votre question", key="chat_box", placeholder="Écrivez votre question…")
            st.button("📤 Envoyer", type="primary", on_click=queue_question)

            pending = st.session_state.pop("to_ask", None)
            if pending:
                st.session_state.messages.append({"role": "user", "content": pending})
                ctx = load_context()
                with st.spinner("Recherche et génération…"):
                    if mode.startswith("Agent"):
                        from maintidoc.agent import MaintiDocAgent

                        result = MaintiDocAgent(ctx).run(pending)
                        if result["tool_calls"]:
                            st.caption("Outils : " + " → ".join(c.get("tool", "?") for c in result["tool_calls"]))
                    else:
                        from maintidoc.rag import rag_answer

                        result = rag_answer(pending, ctx, top_k=top_k, where=where)
                st.markdown(
                    f'<div class="bubble"><div class="who">🧰 MAINTiDOC · {escape(SETTINGS.ollama_model)}</div>'
                    f'{escape(result["answer"]).replace(chr(10), "<br>")}</div>',
                    unsafe_allow_html=True,
                )
                show_sources(result["sources"])
                st.session_state.messages.append({"role": "assistant", "content": result["answer"], "sources": result["sources"]})
    with right:
        st.markdown('<div class="card"><div class="sec">Comment ça marche</div>', unsafe_allow_html=True)
        for i, text in enumerate([
            "Le PDF est découpé en passages avec leur page.",
            "CLIP et les embeddings transforment le tout en vecteurs.",
            "Votre question retrouve les passages proches.",
            "Qwen répond en citant ces passages.",
        ], start=1):
            st.markdown(f'<div class="step"><i>{i}</i><span>{text}</span></div>', unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

# -------------------- Image --------------------
with tab_img:
    st.markdown('<div class="sec">Analyser une photographie</div>', unsafe_allow_html=True)
    image_file = st.file_uploader("Photo d'un panneau ou d'un schéma", type=["png", "jpg", "jpeg"])
    if image_file and manifest:
        img_path = SETTINGS.data_dir / ("uploaded_image" + Path(image_file.name).suffix)
        img_path.write_bytes(image_file.getvalue())
        col1, col2 = st.columns(2)
        with col1:
            st.image(str(img_path), caption="Photo transmise")
        with col2:
            ctx = load_context()
            from maintidoc.images import describe_with_vlm, find_similar_images

            with st.spinner("Recherche CLIP…"):
                description = describe_with_vlm(img_path, SETTINGS) or "Description VLM non configurée."
                hits = find_similar_images(img_path, ctx.store, ctx.clip, ctx.text_embedder, SETTINGS, top_k=top_k)
            st.markdown(f"**Description :** {description}")
            show_sources(hits)
    elif not manifest:
        st.info("Construisez d'abord l'index.")

# -------------------- Historique & tickets --------------------
with tab_ticket:
    st.markdown('<div class="sec">Historique des interventions (simulation MCP)</div>', unsafe_allow_html=True)
    HISTORY = {
        "P-101": [("2026-11-12", "Remplacement capteur température", "Karim"),
                  ("2026-10-28", "Voyant orange — serrage connecteur", "Salma")],
        "P-205": [("2026-11-20", "Contrôle périodique du panneau", "Assaad")],
    }
    OPEN = {"P-101": ["TK-0042 : contrôle du voyant (ouvert)"], "P-205": []}
    equipment = st.text_input("Identifiant de l'équipement", value="P-101")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("📜 Consulter l'historique", use_container_width=True):
            st.session_state.equip_shown = equipment
    with c2:
        if st.button("🎫 Préparer un ticket", use_container_width=True):
            st.session_state.draft = {
                "equipment": equipment,
                "title": "Vérification du voyant orange",
                "description": truncate(
                    st.session_state.messages[-1]["content"] if st.session_state.get("messages") else "Contrôle demandé",
                    250,
                ),
                "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            st.session_state.approved = False
    if st.session_state.get("equip_shown"):
        e = st.session_state.equip_shown
        for date, action, who in HISTORY.get(e, []):
            st.markdown(f"- **{date}** · {action} · *{who}*")
        st.markdown("**Tickets ouverts :** " + (", ".join(OPEN.get(e, [])) or "aucun"))
    if st.session_state.get("draft"):
        d = st.session_state.draft
        st.markdown(
            f'<div class="ticket"><b>Brouillon — {escape(d["equipment"])}</b><br>'
            f'Titre : {escape(d["title"])}<br>Description : {escape(d["description"])}<br>'
            f'Préparé le {d["created"]}</div>',
            unsafe_allow_html=True,
        )
        if st.button("✅ Approuver et créer le ticket"):
            st.session_state.approved = True
        if st.session_state.get("approved"):
            st.success("Ticket créé (simulation) après validation humaine.")

# -------------------- Corpus --------------------
with tab_corpus:
    if manifest:
        st.markdown('<div class="sec">Échantillons du corpus</div>', unsafe_allow_html=True)
        if st.button("Afficher des échantillons"):
            ctx = load_context()
            for typ in ["texte", "tableau", "image"]:
                st.markdown(f"**{typ}**")
                hits = ctx.store.query(ctx.embed_query("maintenance procédure équipement"), top_k=2, where={"type": typ})
                show_sources(hits)
        with st.expander("Manifeste JSON"):
            st.json(manifest)
    else:
        st.info("Aucun index.")

st.markdown('<div class="foot">MAINTiDOC · sources vérifiables · aucun pilotage · validation humaine obligatoire</div>', unsafe_allow_html=True)
