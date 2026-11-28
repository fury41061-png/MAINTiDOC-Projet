"""MAINTiDOC — centre de contrôle documentaire.

Interface Streamlit : chat sourcé, analyse d'image, historique/tickets et corpus.
Les modèles ne se chargent qu'à la première demande.

Lancement : streamlit run app.py
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st

from maintidoc.config import get_settings
from maintidoc.utils import SearchHit, read_json, truncate

st.set_page_config(page_title="MAINTiDOC — Centre de contrôle", page_icon="🧰", layout="wide")

# ------------------------------------------------------------------ Icons SVG
ICO = {
    "tool": '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-3 3-3-3 3-3z"/></svg>',
    "chat": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 12a8 8 0 0 1-8 8H7l-4 3v-7a8 8 0 0 1 8-8h2a8 8 0 0 1 8 8z"/></svg>',
    "image": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m3 17 5-5 4 4 3-3 6 6"/></svg>',
    "ticket": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 8a2 2 0 0 0 0 4v4h18v-4a2 2 0 0 1 0-4V4H3z"/><path d="M9 4v16" stroke-dasharray="2 2"/></svg>',
    "db": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>',
    "gear": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="3"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2"/></svg>',
    "send": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m3 11 18-8-8 18-2-8-8-2z"/></svg>',
    "check": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="m4 12 5 5L20 6"/></svg>',
    "spark": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 2v4m0 12v4M2 12h4m12 0h4M5 5l3 3m8 8 3 3M19 5l-3 3M8 16l-3 3"/></svg>',
    "file": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>',
}

# ------------------------------------------------------------------ Style
st.markdown(
    f"""
    <style>
    :root{{--navy:#0b1f33;--blue:#1479c9;--teal:#0fa8a0;--ink:#1b2f42;--muted:#6b7f93;
           --line:#dfe8f1;--amber:#c8791b;}}
    .block-container{{padding-top:1rem;max-width:1300px;}}
    .stApp{{background:linear-gradient(180deg,#eef4fa,#f7fafc 60%);}}
    h1,h2,h3,h4{{color:var(--navy);}}

    /* Barre latérale sombre */
    [data-testid="stSidebar"]{{background:#0b1f33 !important;}}
    [data-testid="stSidebar"] *{{color:#dceaf7 !important;}}
    [data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3{{color:#fff !important;}}
    [data-testid="stSidebar"] .stCaption{{color:#9fb6cc !important;}}
    [data-testid="stSidebar"] .stButton>button{{background:#163a5c !important;color:#fff !important;border:1px solid #2a587d !important;}}
    [data-testid="stSidebar"] .stButton>button[kind="primary"]{{background:linear-gradient(110deg,#1479c9,#0fa8a0) !important;border:none !important;}}
    [data-testid="stSidebar"] input,[data-testid="stSidebar"] textarea{{background:#122f49 !important;color:#fff !important;}}
    [data-testid="stSidebar"] [data-testid="stFileUploader"] section{{background:#122f49 !important;border-color:#2a587d !important;}}
    [data-testid="stSidebar"] hr{{border-color:#27435e !important;}}

    /* En-tête */
    .top{{background:linear-gradient(100deg,#0b1f33 0%,#123b60 55%,#0fa8a0 140%);border-radius:18px;
          padding:20px 26px;color:#fff;display:flex;align-items:center;justify-content:space-between;gap:18px;
          box-shadow:0 12px 28px rgba(11,31,51,.22);}}
    .brand{{display:flex;align-items:center;gap:14px;}}
    .logo{{width:48px;height:48px;border-radius:14px;background:rgba(255,255,255,.14);
           border:1px solid rgba(255,255,255,.3);display:flex;align-items:center;justify-content:center;color:#fff;}}
    .brand h1{{margin:0;color:#fff;font-size:24px;font-weight:800;letter-spacing:-.4px;}}
    .brand p{{margin:3px 0 0;color:#c6dcee;font-size:12px;letter-spacing:.4px;text-transform:uppercase;}}
    .chips{{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;}}
    .chip{{background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.26);border-radius:999px;
           padding:6px 12px;font-size:11px;font-weight:700;white-space:nowrap;}}
    .dot{{display:inline-block;width:7px;height:7px;border-radius:50%;background:#57e0a0;margin-right:6px;}}
    .dot.off{{background:#ffb35c;}}

    /* Cartes */
    .card{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 16px;
           box-shadow:0 4px 14px rgba(11,31,51,.05);}}
    .kpi{{display:flex;align-items:center;gap:12px;}}
    .kpi .ic{{width:36px;height:36px;border-radius:10px;background:#eaf4fb;color:var(--blue);
              display:flex;align-items:center;justify-content:center;flex:0 0 36px;}}
    .kpi b{{display:block;font-size:20px;color:var(--navy);line-height:1.1;}}
    .kpi span{{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;font-weight:700;}}
    .sec{{font-size:13px;font-weight:800;color:var(--navy);margin:2px 0 9px;display:flex;align-items:center;gap:7px;}}
    .hint{{font-size:12px;color:var(--muted);line-height:1.6;}}

    /* Conversations */
    .msg{{display:flex;gap:10px;margin:10px 0;}}
    .msg .av{{width:30px;height:30px;border-radius:9px;display:flex;align-items:center;justify-content:center;
              flex:0 0 30px;background:var(--blue);color:#fff;font-size:14px;}}
    .msg.me .av{{background:var(--teal);}}
    .bubble{{flex:1;border:1px solid var(--line);border-radius:14px;padding:11px 14px;background:#fff;
             font-size:13px;line-height:1.6;box-shadow:0 2px 8px rgba(11,31,51,.04);}}
    .msg.me .bubble{{background:#eaf4fb;border-color:#d2e6f6;}}
    .who{{font-size:10.5px;font-weight:800;color:var(--blue);margin-bottom:4px;text-transform:uppercase;letter-spacing:.4px;}}
    .msg.me .who{{color:var(--teal);}}

    /* Sources */
    .src{{border:1px solid var(--line);border-left:3px solid var(--blue);border-radius:10px;
          background:#fff;padding:9px 12px;margin:7px 0;}}
    .src.image{{border-left-color:var(--teal);}}
    .src.tableau{{border-left-color:var(--amber);}}
    .src b{{font-size:11.5px;color:var(--navy);}}
    .src p{{font-size:11.5px;color:#40536a;margin:5px 0 0;line-height:1.5;}}
    .pill{{display:inline-block;border-radius:999px;padding:1px 8px;font-size:9.5px;font-weight:800;
           background:#e8f1fb;color:var(--blue);margin-right:6px;}}
    .pill.image{{background:#e2f7f5;color:#0d7f7f;}}
    .pill.tableau{{background:#fdf0df;color:#a45f12;}}
    .ok{{color:#0f7b57;font-weight:800;font-size:11.5px;}}
    .warn{{color:#a85c0e;font-weight:800;font-size:11.5px;}}
    .ticket{{border:1px dashed var(--amber);background:#fffaf1;border-radius:12px;padding:14px;}}
    .step{{display:flex;gap:9px;margin:8px 0;font-size:11.5px;color:#40536a;line-height:1.5;}}
    .step i{{width:20px;height:20px;flex:0 0 20px;border-radius:6px;background:#eaf4fb;color:var(--blue);
             font-style:normal;font-weight:800;font-size:10px;display:flex;align-items:center;justify-content:center;}}
    .foot{{text-align:center;color:var(--muted);font-size:10.5px;margin-top:22px;border-top:1px solid var(--line);padding-top:10px;}}
    .stTabs [data-baseweb="tab-list"]{{gap:4px;background:#e6eef7;padding:5px;border-radius:12px;}}
    .stTabs [data-baseweb="tab"]{{border-radius:9px;padding:8px 15px;font-weight:700;font-size:12px;color:#5b7590;}}
    .stTabs [aria-selected="true"]{{background:#fff;color:var(--navy);box-shadow:0 2px 7px rgba(11,31,51,.09);}}
    .stButton>button{{border-radius:9px;font-size:12.5px;font-weight:700;}}
    .stButton>button[kind="primary"]{{background:linear-gradient(110deg,#1479c9,#0fa8a0);border:none;}}
    </style>
    """,
    unsafe_allow_html=True,
)

SETTINGS = get_settings()
SETTINGS.ensure_dirs()

st.markdown(
    f"""
    <div class="top">
      <div class="brand">
        <div class="logo">{ICO['tool']}</div>
        <div><h1>MAINTiDOC</h1><p>Centre de contrôle documentaire · maintenance</p></div>
      </div>
      <div class="chips">
        <span class="chip"><span class="dot"></span>Qwen {escape(SETTINGS.ollama_model)} · local</span>
        <span class="chip"><span class="dot"></span>Embeddings CLIP</span>
        <span class="chip">RAG + agent</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ Sidebar
with st.sidebar:
    st.markdown("### 📁 Documents")
    uploaded = st.file_uploader("Déposer un PDF", type=["pdf"])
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
                st.success(f"{manifest['total']} passages prêts.")
            except Exception as exc:
                st.error(f"Échec : {exc}")

    st.markdown("### ⚙️ Moteur")
    mode = st.radio("Mode", ["Agent (LangChain)", "RAG direct"])
    top_k = st.slider("Passages", 1, 10, SETTINGS.top_k)
    filter_type = st.selectbox("Type de source", ["Tous", "texte", "tableau", "image"])
    st.caption(f"{SETTINGS.ollama_model} · {SETTINGS.ollama_host}")

    if st.button("🧪 Tester le modèle", use_container_width=True):
        with st.spinner("Connexion locale…"):
            try:
                import ollama

                reply = ollama.chat(
                    model=SETTINGS.ollama_model,
                    messages=[{"role": "user", "content": "Réponds uniquement par MODELE_OK"}],
                    options={"temperature": 0},
                )
                st.success(reply["message"]["content"][:80])
            except Exception as exc:
                st.error(f"Ollama injoignable : {exc}")
    st.markdown("---")
    st.caption("Aucun pilotage machine · ticket après validation humaine.")

where = None if filter_type == "Tous" else {"type": filter_type}

# ------------------------------------------------------------------ Indicateurs
manifest_path = SETTINGS.index_dir / "manifest.json"
manifest = read_json(manifest_path) if manifest_path.exists() else None

if manifest:
    data = [
        ("db", manifest["total"], "passages"),
        ("file", manifest["text_chunks"], "textes"),
        ("ticket", manifest["tables"], "tableaux"),
        ("image", manifest["images"], "images"),
    ]
    cols = st.columns(4)
    for col, (icon, num, label) in zip(cols, data):
        with col:
            st.markdown(
                f'<div class="card kpi"><div class="ic">{ICO[icon]}</div><div><b>{num}</b>'
                f'<span>{label}</span></div></div>',
                unsafe_allow_html=True,
            )
    st.markdown(
        f'<div class="card"><span class="ok">● Système prêt</span> · {manifest["backend"]} · '
        f'{"CLIP 512-d" if manifest["use_clip"] else "embeddings texte"} · {escape(str(manifest["pdf"]))}</div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        f'<div class="card"><span class="warn">● Index absent</span> · '
        f'cliquez sur « Construire l\'index ».</div>',
        unsafe_allow_html=True,
    )


@st.cache_resource(show_spinner="Initialisation du moteur…")
def load_context():
    from maintidoc.indexer import get_context

    return get_context(SETTINGS)


def queue_question() -> None:
    value = st.session_state.get("chat_box", "").strip()
    if value:
        st.session_state.to_ask = value
        st.session_state.chat_box = ""


def show_sources(sources) -> None:
    if not sources:
        return
    st.markdown(f'<div class="sec">{ICO["db"]} Sources consultées</div>', unsafe_allow_html=True)
    for rank, item in enumerate(sources, start=1):
        hit = item if isinstance(item, SearchHit) else SearchHit(
            id=item["id"], content=item["content"], metadata=item["metadata"], score=item["score"]
        )
        hit.metadata.setdefault("_rank", rank)
        typ = hit.metadata.get("type", "texte")
        st.markdown(
            f'<div class="src {typ}"><b><span class="pill {typ}">{typ}</span>'
            f'{escape(f"{hit.ref} {hit.label}")} · {hit.score:.3f}</b>'
            f'<p>{escape(truncate(hit.content, 320)).replace(chr(10), "<br>")}</p></div>',
            unsafe_allow_html=True,
        )
        image_path = hit.metadata.get("image_path")
        if image_path and Path(image_path).exists():
            st.image(image_path, caption=hit.label, width=240)


tab_chat, tab_img, tab_ticket, tab_corpus = st.tabs(
    ["💬 Chat", "🖼️ Image", "🎫 Tickets", "📊 Corpus"]
)

# ------------------------------------------------------------------ Chat
with tab_chat:
    main_col, side_col = st.columns([3, 1], gap="large")
    with main_col:
        if not manifest:
            st.info("Construisez d'abord l'index.")
        else:
            if "messages" not in st.session_state:
                st.session_state.messages = []

            bar_left, bar_right = st.columns([3, 1])
            with bar_left:
                st.markdown(f'<div class="sec">{ICO["chat"]} Conversation</div>', unsafe_allow_html=True)
            with bar_right:
                if st.button("🧹 Effacer", use_container_width=True):
                    st.session_state.messages = []

            for example in [
                "Que dit le document sur l'attention ?",
                "Contribution principale du Transformer ?",
            ]:
                if st.button("✨ " + example, key="ex_" + example[:10]):
                    st.session_state.to_ask = example

            for msg in st.session_state.messages:
                me = msg["role"] == "user"
                av, who = ("🧑", "Technicien") if me else ("🧰", "MAINTiDOC")
                st.markdown(
                    f'<div class="msg {"me" if me else ""}"><div class="av">{av}</div>'
                    f'<div class="bubble"><div class="who">{who}</div>'
                    f'{escape(msg["content"]).replace(chr(10), "<br>")}</div></div>',
                    unsafe_allow_html=True,
                )
                if not me:
                    show_sources(msg.get("sources", []))

            st.text_input("Question", key="chat_box", placeholder="Votre question technique…", label_visibility="collapsed")
            st.button("📤 Envoyer", type="primary", on_click=queue_question)

            pending = st.session_state.pop("to_ask", None)
            if pending:
                st.session_state.messages.append({"role": "user", "content": pending})
                ctx = load_context()
                with st.spinner("Recherche et rédaction…"):
                    if mode.startswith("Agent"):
                        from maintidoc.agent import MaintiDocAgent

                        result = MaintiDocAgent(ctx).run(pending)
                        if result["tool_calls"]:
                            st.caption("Outils : " + " → ".join(c.get("tool", "?") for c in result["tool_calls"]))
                    else:
                        from maintidoc.rag import rag_answer

                        result = rag_answer(pending, ctx, top_k=top_k, where=where)
                st.markdown(
                    f'<div class="msg"><div class="av">🧰</div><div class="bubble">'
                    f'<div class="who">MAINTiDOC · {escape(SETTINGS.ollama_model)}</div>'
                    f'{escape(result["answer"]).replace(chr(10), "<br>")}</div></div>',
                    unsafe_allow_html=True,
                )
                show_sources(result["sources"])
                st.session_state.messages.append(
                    {"role": "assistant", "content": result["answer"], "sources": result["sources"]}
                )
    with side_col:
        st.markdown(
            f'<div class="card"><div class="sec">{ICO["gear"]} Méthode</div>'
            '<div class="step"><i>1</i><span>Le PDF est découpé en passages paginés.</span></div>'
            '<div class="step"><i>2</i><span>CLIP encode texte et figures.</span></div>'
            '<div class="step"><i>3</i><span>La question retrouve les passages proches.</span></div>'
            '<div class="step"><i>4</i><span>Qwen répond avec des citations.</span></div></div>',
            unsafe_allow_html=True,
        )
        st.write("")
        st.markdown(
            '<div class="card"><div class="sec">⚠️ Limites</div>'
            '<div class="hint">Réponses fondées sur le corpus uniquement. Aucun diagnostic garanti, '
            'aucun pilotage d\'équipement.</div></div>',
            unsafe_allow_html=True,
        )

# ------------------------------------------------------------------ Image
with tab_img:
    st.markdown(f'<div class="sec">{ICO["image"]} Analyse d\'une photographie</div>', unsafe_allow_html=True)
    image_file = st.file_uploader("Photo d'un panneau ou schéma", type=["png", "jpg", "jpeg"])
    if image_file and manifest:
        img_path = SETTINGS.data_dir / ("uploaded_image" + Path(image_file.name).suffix)
        img_path.write_bytes(image_file.getvalue())
        c1, c2 = st.columns(2)
        with c1:
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.image(str(img_path), caption="Photo transmise")
            st.markdown("</div>", unsafe_allow_html=True)
        with c2:
            ctx = load_context()
            from maintidoc.images import describe_with_vlm, find_similar_images

            with st.spinner("Description et recherche CLIP…"):
                description = describe_with_vlm(img_path, SETTINGS) or "Description VLM non configurée."
                hits = find_similar_images(img_path, ctx.store, ctx.clip, ctx.text_embedder, SETTINGS, top_k=top_k)
            st.markdown(f"**Description :** {description}")
            show_sources(hits)
    elif not manifest:
        st.info("Index absent.")

# ------------------------------------------------------------------ Tickets
with tab_ticket:
    st.markdown(f'<div class="sec">{ICO["ticket"]} Historique & tickets — simulation MCP</div>', unsafe_allow_html=True)
    HISTORY = {
        "P-101": [("2026-11-12", "Remplacement capteur température", "Karim"),
                  ("2026-10-28", "Voyant orange — serrage connecteur", "Salma")],
        "P-205": [("2026-11-20", "Contrôle périodique du panneau", "Assaad")],
    }
    OPEN = {"P-101": ["TK-0042 : contrôle du voyant (ouvert)"], "P-205": []}
    equipment = st.text_input("Identifiant équipement", value="P-101")
    a, b = st.columns(2)
    with a:
        if st.button("📜 Historique", use_container_width=True):
            st.session_state.equip = equipment
    with b:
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
    if st.session_state.get("equip"):
        e = st.session_state.equip
        for date, action, who in HISTORY.get(e, []):
            st.markdown(f"- **{date}** · {action} · *{who}*")
        st.markdown("**Tickets ouverts :** " + (", ".join(OPEN.get(e, [])) or "aucun"))
    if st.session_state.get("draft"):
        d = st.session_state.draft
        ticket_id = "TK-" + hashlib.sha256((d["equipment"] + d["title"]).encode()).hexdigest()[:6].upper()
        st.markdown(
            f'<div class="ticket"><b>Brouillon · {escape(d["equipment"])}</b><br>'
            f'ID calculé (idempotent) : <b>{ticket_id}</b><br>'
            f'Titre : {escape(d["title"])}<br>Description : {escape(d["description"])}<br>'
            f'Préparé le {d["created"]}</div>',
            unsafe_allow_html=True,
        )
        token = st.text_input("Token d'approbation humaine", type="password")
        if st.button("✅ Approuver et créer le ticket"):
            if token.strip():
                st.session_state.approved = True
            else:
                st.warning("Un token d'approbation est requis.")
        if st.session_state.get("approved"):
            st.success(f"Ticket {ticket_id} créé (simulation) après validation humaine.")

# ------------------------------------------------------------------ Corpus
with tab_corpus:
    if manifest:
        st.markdown(f'<div class="sec">{ICO["db"]} Manifeste de l\'index</div>', unsafe_allow_html=True)
        if st.button("Charger des échantillons"):
            ctx = load_context()
            for typ in ["texte", "tableau", "image"]:
                st.markdown(f"**{typ}**")
                hits = ctx.store.query(ctx.embed_query("maintenance procédure équipement"), top_k=2, where={"type": typ})
                show_sources(hits)
        with st.expander("Données brutes (JSON)"):
            st.json(manifest)
    else:
        st.info("Index absent.")

st.markdown('<div class="foot">MAINTiDOC · sources vérifiables · aucun pilotage · validation humaine obligatoire</div>', unsafe_allow_html=True)
