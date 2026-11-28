"""Interface Streamlit — MAINTiDOC.

Démo : chat documentaire sourcé, analyse d'image, historique et ticket
avec validation humaine, exploration du corpus.

Lancement : streamlit run app.py
"""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st

from maintidoc.agent import MaintiDocAgent
from maintidoc.config import get_settings
from maintidoc.images import describe_with_vlm, find_similar_images
from maintidoc.indexer import build_index, get_context
from maintidoc.rag import rag_answer
from maintidoc.utils import SearchHit, truncate

st.set_page_config(page_title="MAINTiDOC — Assistant maintenance", page_icon="🧰", layout="wide")

# ------------------------------------------------------------------ Style
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    :root{--navy:#0e2b49;--blue:#1769aa;--teal:#12a3a3;--ink:#1b2b3a;--muted:#71839a;
          --line:#e3eaf2;--soft:#f5f8fc;--amber:#d98324;}
    html,body,[class*="css"]{font-family:'Inter',-apple-system,'Segoe UI',sans-serif;}
    .block-container{padding-top:1.4rem;padding-bottom:2rem;max-width:1240px;}
    .stApp{background:linear-gradient(180deg,#f7faff 0%,#f2f6fb 100%);}

    /* Bandeau */
    .hero{position:relative;overflow:hidden;border-radius:20px;padding:26px 30px;color:#fff;
          background:linear-gradient(115deg,#0e2b49 0%,#1769aa 52%,#12a3a3 100%);
          box-shadow:0 18px 40px rgba(14,43,73,.22);margin-bottom:16px;}
    .hero:after{content:"";position:absolute;right:-60px;top:-90px;width:280px;height:280px;
          border-radius:50%;background:rgba(255,255,255,.07);}
    .hero h1{margin:0;font-size:30px;font-weight:800;letter-spacing:-.6px;}
    .hero p{margin:6px 0 14px;font-size:14px;opacity:.92;max-width:760px;line-height:1.5;}
    .tag{display:inline-block;background:rgba(255,255,255,.15);border:1px solid rgba(255,255,255,.3);
         border-radius:999px;padding:4px 12px;font-size:11px;margin-right:6px;font-weight:700;}
    .hero-metrics{display:flex;gap:18px;margin-top:14px;flex-wrap:wrap;}
    .hero-metrics div{font-size:12px;opacity:.9;}
    .hero-metrics b{font-size:16px;display:block;opacity:1;}

    /* Cartes */
    .card{background:#fff;border:1px solid var(--line);border-radius:16px;padding:16px 18px;
          box-shadow:0 6px 20px rgba(14,43,73,.06);height:100%;}
    .card:hover{box-shadow:0 10px 26px rgba(14,43,73,.1);transition:.2s;}
    .kpi{text-align:center;}
    .kpi .num{font-size:25px;font-weight:800;color:var(--navy);line-height:1.15;}
    .kpi .lbl{font-size:10.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.7px;font-weight:600;}
    .section-title{font-size:14px;font-weight:800;color:var(--navy);margin:2px 0 10px;
                   display:flex;align-items:center;gap:7px;}
    .hint{color:var(--muted);font-size:12.5px;line-height:1.6;}

    /* Onglets */
    .stTabs [data-baseweb="tab-list"]{gap:8px;background:#eaf1f8;padding:5px;border-radius:14px;}
    .stTabs [data-baseweb="tab"]{border-radius:10px;padding:9px 18px;font-weight:700;font-size:13px;color:#54708d;}
    .stTabs [aria-selected="true"]{background:#fff;color:var(--navy);box-shadow:0 2px 8px rgba(14,43,73,.1);}

    /* Conversation */
    .bubble{border-radius:16px 16px 16px 4px;padding:13px 17px;margin:10px 0;border:1px solid var(--line);
            background:#fff;box-shadow:0 3px 12px rgba(14,43,73,.06);line-height:1.6;font-size:13.5px;}
    .bubble.you{border-radius:16px 16px 4px 16px;background:linear-gradient(135deg,#edf5fd,#e2effb);
                border-color:#d3e5f6;margin-left:12%;}
    .bubble .who{font-size:11px;font-weight:800;letter-spacing:.3px;color:var(--blue);margin-bottom:6px;}
    .bubble.you .who{color:var(--teal);}
    .avatar{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;
            border-radius:50%;background:var(--blue);color:#fff;font-size:11px;margin-right:7px;}
    .bubble.you .avatar{background:var(--teal);}

    /* Sources */
    .src{background:#fff;border:1px solid var(--line);border-left:4px solid var(--blue);
         border-radius:12px;padding:11px 14px;margin:8px 0;box-shadow:0 2px 10px rgba(14,43,73,.05);}
    .src.image{border-left-color:var(--teal);}
    .src.tableau{border-left-color:var(--amber);}
    .src-head{font-size:12px;font-weight:800;color:var(--navy);}
    .src-body{font-size:12px;color:#40536a;margin-top:6px;line-height:1.55;}
    .pill{display:inline-block;border-radius:999px;padding:2px 9px;font-size:10px;font-weight:800;
          background:#e8f1fb;color:var(--blue);margin-right:6px;}
    .pill.image{background:#e2f7f5;color:#0d7f7f;}
    .pill.tableau{background:#fdf0df;color:#a45f12;}
    .score{float:right;color:var(--muted);font-size:10.5px;font-weight:700;}
    .bar{height:4px;border-radius:4px;background:#e8eef5;margin-top:8px;overflow:hidden;}
    .bar span{display:block;height:100%;border-radius:4px;background:linear-gradient(90deg,#1769aa,#12a3a3);}

    /* Ticket et alertes */
    .ticket{background:linear-gradient(135deg,#fffaf0,#fff5e3);border:1px dashed var(--amber);
            border-radius:14px;padding:16px;}
    .status-ok{color:#12805c;font-weight:800;font-size:12px;}
    .status-warn{color:#b3651a;font-weight:800;font-size:12px;}
    .flow{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;}
    .flow span{background:#eaf3fb;border:1px solid #d6e6f5;color:#245b8c;border-radius:8px;
               padding:5px 10px;font-size:11px;font-weight:700;}
    .footer{text-align:center;color:var(--muted);font-size:11px;margin-top:26px;padding-top:12px;
            border-top:1px solid var(--line);}

    /* Boutons et champs */
    .stButton>button{border-radius:10px;font-weight:700;font-size:13px;}
    .stButton>button[kind="primary"]{background:linear-gradient(120deg,#1769aa,#12a3a3);border:none;
          box-shadow:0 4px 14px rgba(23,105,170,.25);}
    .stTextInput>div>div>input{border-radius:10px;border-color:#d7e3ee;}
    .stTextInput>div>div>input:focus{border-color:var(--blue);box-shadow:0 0 0 2px rgba(23,105,170,.12);}
    [data-testid="stSidebar"]{background:#fbfdff;border-right:1px solid var(--line);}
    </style>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ Réglages
SETTINGS = get_settings()
SETTINGS.ensure_dirs()

st.markdown(
    """
    <div class="hero">
        <h1>🧰 MAINTiDOC</h1>
        <p>Votre assistant documentaire multimodal : posez une question technique, obtenez une réponse
           sourcée avec sa page, analysez une photo et préparez un ticket soumis à validation humaine.</p>
        <span class="tag">RAG sourcé</span><span class="tag">CLIP</span><span class="tag">Qwen · Ollama</span>
        <span class="tag">LangChain</span><span class="tag">Historique & tickets</span>
        <div class="flow"><span>1. Choisir le PDF</span><span>2. Construire l'index</span>
        <span>3. Poser une question</span><span>4. Vérifier les sources</span><span>5. Valider un ticket</span></div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ Sidebar
with st.sidebar:
    st.markdown('<div class="section-title">📄 Corpus documentaire</div>', unsafe_allow_html=True)
    uploaded = st.file_uploader("Choisir un PDF", type=["pdf"], label_visibility="collapsed")
    active_pdf = SETTINGS.data_dir / "uploaded.pdf" if uploaded is not None else SETTINGS.pdf_path
    if uploaded is not None:
        active_pdf.write_bytes(uploaded.getvalue())
    st.caption(f"Document actif : **{active_pdf.name}**")

    if st.button("🔨 Construire / reconstruire l'index", use_container_width=True, type="primary"):
        with st.spinner("Extraction, embeddings et indexation…"):
            try:
                manifest = build_index(SETTINGS, active_pdf)
                st.cache_resource.clear()
                st.success(f"Index prêt : {manifest['total']} passages ({manifest['backend']}).")
            except Exception as exc:
                st.error(f"Échec de l'indexation : {exc}")

    st.divider()
    st.markdown('<div class="section-title">⚙️ Paramètres</div>', unsafe_allow_html=True)
    mode = st.radio("Mode de réponse", ["Agent (LangChain)", "RAG direct"], label_visibility="collapsed")
    top_k = st.slider("Passages récupérés", 1, 10, SETTINGS.top_k)
    filter_type = st.selectbox("Filtrer le type", ["Tous", "texte", "tableau", "image"])
    st.caption(f"Modèle local : `{SETTINGS.ollama_model}` · `{SETTINGS.ollama_host}`")

    if st.button("🧪 Tester le modèle local", use_container_width=True):
        with st.spinner("Appel à Ollama…"):
            try:
                import ollama

                reply = ollama.chat(
                    model=SETTINGS.ollama_model,
                    messages=[{"role": "user", "content": "Réponds uniquement par MODELE_OK"}],
                    options={"temperature": 0},
                )
                st.success(f"**{SETTINGS.ollama_model}** → {reply['message']['content'][:90]}")
            except Exception as exc:
                st.error(f"Ollama injoignable : {exc}")

    st.divider()
    st.caption("MAINTiDOC v1.0 · aucun pilotage d'équipement · validation humaine obligatoire.")

where = None if filter_type == "Tous" else {"type": filter_type}
ctx = get_context(SETTINGS)

# ------------------------------------------------------------------ KPI
if ctx:
    m = ctx.manifest
    cols = st.columns(4)
    for col, (num, lbl) in zip(cols, [
        (m["total"], "passages indexés"), (m["text_chunks"], "morceaux de texte"),
        (m["tables"], "tableaux"), (m["images"], "images"),
    ]):
        with col:
            st.markdown(
                f'<div class="card kpi"><div class="num">{num}</div><div class="lbl">{lbl}</div></div>',
                unsafe_allow_html=True,
            )
    st.markdown(
        f'<div class="card"><span class="status-ok">● Index prêt</span> · {m["backend"]} · '
        f'{"CLIP 512-d" if ctx.use_clip else "embeddings texte"} · '
        f'document : {escape(str(m["pdf"]))}</div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        '<div class="card"><span class="status-warn">● Aucun index</span> · '
        'lancez la construction dans la barre latérale</div>',
        unsafe_allow_html=True,
    )
st.write("")

# ------------------------------------------------------------------ Onglets
tab_chat, tab_img, tab_ticket, tab_corpus = st.tabs(
    ["💬 Chat documentaire", "🖼️ Analyse d'image", "🎫 Historique & tickets", "📚 Corpus & index"]
)


def show_sources(sources) -> None:
    if not sources:
        return
    st.markdown('<div class="section-title">📎 Sources consultées</div>', unsafe_allow_html=True)
    for rank, item in enumerate(sources, start=1):
        hit = item if isinstance(item, SearchHit) else SearchHit(
            id=item["id"], content=item["content"], metadata=item["metadata"], score=item["score"]
        )
        hit.metadata.setdefault("_rank", rank)
        typ = hit.metadata.get("type", "texte")
        head = escape(f"{hit.ref} {hit.label}")
        body = escape(truncate(hit.content, 420)).replace("\n", "<br>")
        pct = max(0, min(100, int(hit.score * 100)))
        st.markdown(
            f'<div class="src {typ}"><div class="src-head"><span class="pill {typ}">{typ}</span>'
            f'{head}<span class="score">similarité {hit.score:.3f}</span></div>'
            f'<div class="src-body">{body}</div><div class="bar"><span style="width:{pct}%"></span></div></div>',
            unsafe_allow_html=True,
        )
        image_path = hit.metadata.get("image_path")
        if image_path and Path(image_path).exists():
            st.image(image_path, caption=f"Image — {hit.label}", width=300)


def answer_question(question: str) -> None:
    st.markdown(
        f'<div class="bubble you"><div class="who"><span class="avatar">🧑</span> Technicien</div>'
        f'{escape(question)}</div>',
        unsafe_allow_html=True,
    )
    with st.spinner("Recherche dans le corpus et génération…"):
        if mode.startswith("Agent"):
            result = MaintiDocAgent(ctx).run(question)
            if result["tool_calls"]:
                tools = " → ".join(c.get("tool", "?") for c in result["tool_calls"])
                st.caption(f"🧠 Outils utilisés : {tools}")
        else:
            result = rag_answer(
                question, ctx, top_k=top_k, where=where,
                history=[{"role": m["role"], "content": m["content"]} for m in st.session_state.messages[:-1]],
            )
    st.markdown(
        f'<div class="bubble"><div class="who"><span class="avatar">🧰</span> MAINTiDOC · '
        f'{escape(SETTINGS.ollama_model)} (local)</div>'
        f'{escape(result["answer"]).replace(chr(10), "<br>")}</div>',
        unsafe_allow_html=True,
    )
    show_sources(result["sources"])
    st.session_state.messages.append({"role": "assistant", "content": result["answer"], "sources": result["sources"]})


# -------------------- Onglet 1 : chat --------------------
with tab_chat:
    if "messages" not in st.session_state:
        st.session_state.messages = []

    st.markdown('<div class="section-title">✨ Questions suggérées</div>', unsafe_allow_html=True)
    chips = st.columns(3)
    for col, example in zip(chips, [
        "Que dit le document sur le mécanisme d'attention ?",
        "Quelle est la contribution principale du Transformer ?",
        "Retrouve le schéma de l'architecture du modèle.",
    ]):
        if col.button(example, use_container_width=True):
            st.session_state.to_ask = example
            st.rerun()

    st.markdown('<div class="section-title">💬 Conversation</div>', unsafe_allow_html=True)
    if not ctx:
        st.info("Construisez d'abord l'index depuis la barre latérale.")
    else:
        if not st.session_state.messages:
            st.markdown(
                '<div class="card hint">👋 Posez une question sur le document. La réponse sera sourcée '
                '(document, page, type) et générée par <b>Qwen en local</b>. '
                'Exemple : « Que signifie ce voyant orange ? Consulte les dernières interventions et '
                'prépare un ticket. »</div>',
                unsafe_allow_html=True,
            )
        for msg in st.session_state.messages:
            if msg["role"] == "user":
                st.markdown(
                    f'<div class="bubble you"><div class="who"><span class="avatar">🧑</span> Technicien</div>'
                    f'{escape(msg["content"])}</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<div class="bubble"><div class="who"><span class="avatar">🧰</span> MAINTiDOC</div>'
                    f'{escape(msg["content"]).replace(chr(10), "<br>")}</div>',
                    unsafe_allow_html=True,
                )
                show_sources(msg.get("sources", []))

        st.text_input(
            "Votre question", key="chat_box",
            placeholder="✍️ Écrivez votre question technique ici…",
            label_visibility="collapsed",
        )
        if st.button("📤 Envoyer la question", type="primary"):
            value = st.session_state.get("chat_box", "").strip()
            if value:
                st.session_state.to_ask = value
                st.session_state.chat_box = ""

        pending = st.session_state.pop("to_ask", None)
        if pending:
            st.session_state.messages.append({"role": "user", "content": pending})
            answer_question(pending)

# -------------------- Onglet 2 : image --------------------
with tab_img:
    st.markdown(
        '<div class="card"><div class="section-title">🔍 Recherche par photographie</div>'
        '<div class="hint">Déposez une photo de panneau ou de schéma : le système la décrit '
        '(VLM si disponible) et retrouve les images similaires du corpus avec CLIP.</div></div>',
        unsafe_allow_html=True,
    )
    st.write("")
    image_file = st.file_uploader("Photographie à analyser", type=["png", "jpg", "jpeg"], key="img_upload")
    if image_file and ctx:
        img_path = SETTINGS.data_dir / ("uploaded_image" + Path(image_file.name).suffix)
        img_path.write_bytes(image_file.getvalue())
        col1, col2 = st.columns(2)
        with col1:
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.image(str(img_path), caption="Photo transmise")
            with st.spinner("Description…"):
                description = describe_with_vlm(img_path, SETTINGS) or (
                    "Pas de VLM configuré. La recherche utilise directement la similarité CLIP."
                )
            st.markdown("**Description :** " + description)
            st.markdown("</div>", unsafe_allow_html=True)
        with col2:
            with st.spinner("Recherche d'images similaires…"):
                hits = find_similar_images(img_path, ctx.store, ctx.clip, ctx.text_embedder, SETTINGS, top_k=top_k)
            if hits:
                st.markdown('<div class="section-title">Résultats</div>', unsafe_allow_html=True)
                for hit in hits:
                    show_sources([hit])
            else:
                st.info("Aucune image indexée. Construisez l'index avec un PDF contenant des figures.")
    elif not ctx:
        st.info("Construisez d'abord l'index.")

# -------------------- Onglet 3 : historique & tickets --------------------
with tab_ticket:
    st.markdown(
        '<div class="card"><div class="section-title">🕘 Historique des interventions & tickets</div>'
        '<div class="hint">Aperçu du workflow prévu à l\'étape 3 (serveur MCP). Données de simulation : '
        'aucun ticket n\'est créé sans <b>validation humaine explicite</b>.</div></div>',
        unsafe_allow_html=True,
    )
    st.write("")

    HISTORY = {
        "P-101": [
            {"date": "2026-11-12", "intervention": "Remplacement du capteur de température", "technicien": "Karim"},
            {"date": "2026-10-28", "intervention": "Voyant orange — serrage connecteur", "technicien": "Salma"},
        ],
        "P-205": [
            {"date": "2026-11-20", "intervention": "Contrôle périodique du panneau", "technicien": "Assaad"},
        ],
    }
    OPEN_TICKETS = {"P-101": ["TK-0042 : contrôle du voyant (ouvert)"], "P-205": []}

    equipment = st.text_input("Identifiant de l'équipement", value="P-101", label_visibility="collapsed")
    st.caption("Identifiant de l'équipement")
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("📜 Consulter l'historique", use_container_width=True):
            st.session_state.history_shown = equipment
    with col_b:
        if st.button("🎫 Préparer un ticket", use_container_width=True):
            st.session_state.draft = {
                "equipment": equipment,
                "title": "Vérification du voyant orange",
                "description": truncate(
                    st.session_state.messages[-1]["content"] if st.session_state.messages else "Contrôle demandé",
                    300,
                ),
                "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            st.session_state.approved = False

    if st.session_state.get("history_shown"):
        e = st.session_state.history_shown
        st.markdown(f'<div class="section-title">Interventions — {escape(e)}</div>', unsafe_allow_html=True)
        for row in HISTORY.get(e, []):
            st.markdown(f"- **{row['date']}** · {row['intervention']} · *{row['technicien']}*")
        st.markdown('<div class="section-title">Tickets ouverts</div>', unsafe_allow_html=True)
        for t in OPEN_TICKETS.get(e, []) or ["Aucun ticket ouvert."]:
            st.markdown(f"- {t}")

    if st.session_state.get("draft"):
        d = st.session_state.draft
        st.markdown('<div class="ticket">', unsafe_allow_html=True)
        st.markdown(f"**🎫 Brouillon de ticket — {escape(d['equipment'])}**")
        st.markdown(f"- **Titre :** {escape(d['title'])}")
        st.markdown(f"- **Description :** {escape(d['description'])}")
        st.markdown(f"- **Préparé le :** {d['created']}")
        st.markdown("</div>", unsafe_allow_html=True)
        if st.button("✅ Approuver et créer le ticket (validation humaine)"):
            st.session_state.approved = True
        if st.session_state.get("approved"):
            st.success("Ticket créé (simulation) — approbation humaine enregistrée.")

# -------------------- Onglet 4 : corpus --------------------
with tab_corpus:
    if ctx:
        st.markdown('<div class="section-title">📊 Index construit</div>', unsafe_allow_html=True)
        cols = st.columns(3)
        for col, (key, lbl) in zip(cols, [("pdf", "document"), ("backend", "stockage"), ("dim", "dimensions")]):
            with col:
                st.markdown(
                    f'<div class="card kpi"><div class="num" style="font-size:16px">'
                    f'{escape(str(ctx.manifest.get(key)))}</div><div class="lbl">{lbl}</div></div>',
                    unsafe_allow_html=True,
                )
        st.write("")
        st.markdown('<div class="section-title">Échantillons par type</div>', unsafe_allow_html=True)
        for type_ in ["texte", "tableau", "image"]:
            with st.expander(f"📄 {type_}"):
                hits = ctx.store.query(ctx.embed_query("maintenance procédure équipement"), top_k=3, where={"type": type_})
                if not hits:
                    st.write("Aucun élément.")
                for hit in hits:
                    show_sources([hit])
        with st.expander("Voir le manifeste brut (JSON)"):
            st.json(ctx.manifest)
    else:
        st.info("Aucun index pour le moment.")

st.markdown(
    '<div class="footer">MAINTiDOC · réponses fondées sur des sources vérifiables · '
    "aucun pilotage d'équipement · validation humaine obligatoire</div>",
    unsafe_allow_html=True,
)
