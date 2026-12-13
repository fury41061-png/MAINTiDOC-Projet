"""MAINTiDOC — structure en espace de travail.

Mêmes couleurs que la version précédente. Nouvelle structure :
composeur en haut, navigation verticale à gauche, contenu à droite.
Animations discrètes : apparition du contenu, cartes en cascade, logo animé.

Lancement : streamlit run app.py
"""

from __future__ import annotations

import re
import threading
import uuid
from html import escape
from pathlib import Path

import streamlit as st

from maintidoc.config import get_settings
from maintidoc.utils import SearchHit, read_json, truncate

st.set_page_config(page_title="MAINTiDOC — assistant documentaire", page_icon="🧰", layout="wide")

# ------------------------------------------------------------------ Style (couleurs inchangées)
st.markdown(
    """
    <style>
    :root{
      --paper:#fbfaf4; --ink:#121516; --teal:#20808d; --teal-deep:#13343b;
      --surface:#ffffff; --soft:#f4f3ee; --line:#e3e2db; --muted:#5f6567;
      --teal-pale:#eaf4f5;
    }
    html,body,[class*="css"]{font-family:Inter,ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;}
    /* On cache la barre d'outils Streamlit (Deploy / menu) : l'appli garde son propre en-tete. */
    header[data-testid="stHeader"],[data-testid="stTopBar"],[data-testid="stToolbar"],
    [data-testid="stSidebarNav"]{display:none !important;}
    .block-container{max-width:1240px;padding-top:1.8rem;padding-bottom:3rem;}
    .stApp{background:var(--paper);}
    h1,h2,h3,h4{color:var(--ink);font-weight:600;letter-spacing:-.01em;}

    /* Animations */
    @keyframes fadeUp{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
    @keyframes slideIn{from{opacity:0;transform:translateX(-8px)}to{opacity:1;transform:none}}
    @keyframes breathe{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.45;transform:scale(.8)}}
    .fade{animation:fadeUp .42s cubic-bezier(.2,.7,.3,1) both;}
    .slide{animation:slideIn .35s ease both;}
    .pulse{display:inline-block;animation:breathe 2.2s ease-in-out infinite;}

    /* Logo anime */
    @keyframes logo-spin{to{transform:rotate(360deg)}}
    @keyframes logo-scan{0%,100%{transform:translateY(0);opacity:0}20%,80%{opacity:.9}100%{transform:translateY(24px);opacity:0}}
    @keyframes logo-dot{0%,100%{transform:scale(1);opacity:1}50%{transform:scale(.65);opacity:.5}}
    @keyframes logo-in{from{opacity:0;transform:scale(.82) rotate(-12deg)}to{opacity:1;transform:none}}
    .brandlogo{width:56px;height:56px;flex:0 0 56px;animation:logo-in .7s cubic-bezier(.2,.8,.3,1) both;
               transition:transform .25s ease;}
    .brandlogo:hover{transform:rotate(-6deg) scale(1.06)}
    .brandlogo svg{width:100%;height:100%;overflow:visible}
    .brandlogo .ring{transform-origin:36px 36px;animation:logo-spin 9s linear infinite}
    .brandlogo .scan{animation:logo-scan 3.2s ease-in-out infinite}
    .brandlogo .dot{transform-origin:49px 49px;animation:logo-dot 2.4s ease-in-out infinite}

    /* Haut de page */
    .topbar{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);
            padding-bottom:12px;margin-bottom:20px;}
    .brand{display:flex;align-items:center;gap:13px;}
    .wordmark{font-size:27px;font-weight:600;letter-spacing:-.03em;color:var(--ink);}
    .wordmark span{color:var(--teal);}
    .tagline{font-size:11.5px;color:var(--muted);}
    .composer-label{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em;font-weight:600;margin-bottom:8px;}

    .question{font-size:19px;font-weight:600;line-height:1.4;color:var(--ink);margin:0 0 14px;}
    .answer{font-size:15px;line-height:1.7;color:var(--ink);max-width:68ch;}
    .answer sup{color:var(--teal);font-weight:600;font-size:11px;vertical-align:super;margin-left:2px;}
    .divider{height:1px;background:var(--line);margin:20px 0;}
    .rail-title{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);font-weight:600;margin-bottom:10px;}
    .hint{font-size:12px;color:var(--muted);line-height:1.65;}
    .ok{color:var(--teal);font-weight:600;font-size:11.5px;}
    .warn{color:#9b6c22;font-weight:600;font-size:11.5px;}

    /* Cartes de source en grille */
    .src{background:var(--paper);border:1px solid var(--line);border-radius:9px;padding:11px 12px;
         animation:fadeUp .4s ease both;transition:transform .18s ease,border-color .18s ease;}
    .src:hover{transform:translateY(-2px);border-color:var(--teal);}
    .src .num{width:20px;height:20px;border-radius:6px;background:var(--teal-pale);color:var(--teal);
              font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center;margin-bottom:6px;}
    .src .dom{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;}
    .src .snip{font-size:11.5px;color:var(--ink);line-height:1.45;margin-top:3px;}
    .chip{display:inline-block;border:1px solid var(--line);background:var(--surface);border-radius:999px;
          padding:5px 11px;font-size:11.5px;color:var(--muted);margin:0 6px 6px 0;}
    .chip b{color:var(--teal);}
    .ticket{background:#fffaf1;border:1px dashed #c9b28a;border-radius:10px;padding:14px;font-size:12.5px;line-height:1.6;
            animation:fadeUp .4s ease both;}

    /* Controles */
    .stButton>button{border-radius:8px;font-size:12.5px;border:1px solid var(--line);background:var(--surface);color:var(--ink);
                     transition:transform .15s ease,box-shadow .15s ease;}
    .stButton>button:hover{transform:translateY(-1px);box-shadow:0 3px 8px rgba(18,21,22,.07);}
    .stButton>button[kind="primary"]{background:var(--teal) !important;color:#fff !important;border:none !important;}
    .stTextInput>div>div>input{border-radius:10px;border-color:var(--line);background:var(--surface);font-size:14px;}
    .stTextInput>div>div>input:focus{border-color:var(--teal);box-shadow:0 0 0 2px var(--teal-pale);}
    [data-testid="stSidebar"]{background:var(--paper) !important;border-right:1px solid var(--line);}
    [data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3{font-size:13px;text-transform:uppercase;
        letter-spacing:.08em;color:var(--muted) !important;font-weight:600;}
    /* Libelles explicites et controles clairs dans la barre laterale */
    .field-label{font-size:11px;font-weight:700;color:var(--ink);letter-spacing:.02em;margin:8px 0 2px;}
    [data-testid="stSidebar"] label,[data-testid="stSidebar"] .stRadio label,
    [data-testid="stSidebar"] .stSlider label,[data-testid="stSidebar"] .stSelectbox label{
        color:var(--ink) !important;visibility:visible !important;}
    [data-testid="stSidebar"] [data-baseweb="select"] > div{
        background:var(--surface) !important;border:1px solid var(--line) !important;}
    [data-testid="stSidebar"] [data-baseweb="select"] span{color:var(--ink) !important;}
    [data-testid="stSidebar"] [data-baseweb="radio"] [aria-checked="true"]{
        background-color:var(--teal) !important;border-color:var(--teal) !important;}
    [data-testid="stSidebar"] .stSlider [data-testid="stThumbValue"]{color:var(--teal) !important;}
    [data-testid="stSidebar"] .stSlider [role="slider"]{color:var(--teal) !important;}
    .foot{margin-top:26px;border-top:1px solid var(--line);padding-top:12px;text-align:center;
          font-size:10.5px;color:var(--muted);}
    </style>
    """,
    unsafe_allow_html=True,
)

SETTINGS = get_settings()
SETTINGS.ensure_dirs()

ASSETS = Path(__file__).resolve().parent / "assets"
LOGO_SVG = (ASSETS / "logo-animated.svg").read_text(encoding="utf-8")
MARK_SVG = (ASSETS / "logo-mark.svg").read_text(encoding="utf-8")

st.markdown(
    f"""
    <div class="topbar">
      <div class="brand">
        <div class="brandlogo">{LOGO_SVG}</div>
        <div><div class="wordmark">mainti<span>doc</span></div>
        <div class="tagline">Assistant documentaire pour techniciens de maintenance · réponses sourcées</div></div>
      </div>
      <div class="tagline"><span class="pulse" style="color:var(--teal)">●</span> {escape(SETTINGS.ollama_model)} · local</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ Sidebar
with st.sidebar:
    st.markdown(
        f'<div style="width:40px;height:40px;margin:2px 0 4px 2px">{MARK_SVG}</div>',
        unsafe_allow_html=True,
    )
    st.markdown("### Corpus")
    uploaded = st.file_uploader("Déposer un PDF", type=["pdf"])
    active_pdf = SETTINGS.data_dir / "uploaded.pdf" if uploaded is not None else SETTINGS.pdf_path
    if uploaded is not None:
        active_pdf.write_bytes(uploaded.getvalue())
        # Important : le chemin doit rester celui du PDF téléversé après chaque
        # re-exécution du script, sinon on recherche dans l'ancien document.
        SETTINGS.pdf_path = active_pdf
    st.caption(f"Actif : **{active_pdf.name}**")
    if st.button("Construire l'index", type="primary", use_container_width=True):
        with st.spinner("Extraction et indexation…"):
            try:
                from maintidoc.indexer import build_index

                manifest = build_index(SETTINGS, active_pdf)
                st.cache_resource.clear()
                st.success(f"{manifest['total']} passages prêts.")
            except Exception as exc:
                st.error(f"Échec : {exc}")

    st.markdown("### Réglages")
    st.markdown('<div class="field-label">Mode de réponse</div>', unsafe_allow_html=True)
    mode = st.radio("Mode", ["Agent (LangChain)", "RAG direct"], label_visibility="collapsed")
    st.markdown('<div class="field-label">Passages récupérés</div>', unsafe_allow_html=True)
    top_k = st.slider("Passages récupérés", 1, 10, SETTINGS.top_k, label_visibility="collapsed")
    st.markdown('<div class="field-label">Type de source</div>', unsafe_allow_html=True)
    filter_type = st.selectbox("Type de source", ["Tous", "texte", "tableau", "image"], label_visibility="collapsed")
    st.caption(f"{SETTINGS.ollama_model} · {SETTINGS.ollama_host}")
    if st.button("Tester le modèle local", use_container_width=True):
        with st.spinner("Connexion…"):
            try:
                import ollama

                r = ollama.chat(
                    model=SETTINGS.ollama_model,
                    messages=[{"role": "user", "content": "Réponds uniquement par MODELE_OK"}],
                    options={"temperature": 0},
                )
                st.success(r["message"]["content"][:80])
            except Exception as exc:
                st.error(f"Ollama injoignable : {exc}")

where = None if filter_type == "Tous" else {"type": filter_type}

manifest_path = SETTINGS.index_dir / "manifest.json"
manifest = read_json(manifest_path) if manifest_path.exists() else None

if manifest:
    st.markdown(
        f'<p class="hint"><span class="ok pulse">●</span> {manifest["total"]} passages · '
        f'{manifest["text_chunks"]} textes · {manifest["tables"]} tableaux · {manifest["images"]} images '
        f'· {manifest["backend"]} · {escape(str(manifest["pdf"]))}</p>',
        unsafe_allow_html=True,
    )
else:
    st.markdown('<p class="hint"><span class="warn">●</span> Aucun index — cliquez sur « Construire l\'index ».</p>', unsafe_allow_html=True)


@st.cache_resource(show_spinner="Préparation du moteur…")
def load_context():
    from maintidoc.indexer import get_context

    return get_context(SETTINGS)


def _warm_engine() -> None:
    """Charge les modèles en arrière-plan pendant que l'utilisateur lit la page."""
    try:
        from maintidoc.indexer import get_context

        get_context(SETTINGS)
    except Exception:
        pass


if "engine_warm" not in st.session_state:
    st.session_state.engine_warm = True
    threading.Thread(target=_warm_engine, daemon=True).start()


def queue_question() -> None:
    value = st.session_state.get("chat_box", "").strip()
    if value:
        st.session_state.to_ask = value
        st.session_state.chat_box = ""
        st.session_state.section = "Question"


def render_citations(text: str) -> str:
    safe = escape(text)
    return re.sub(r"\[S(\d+)\]", lambda m: f"<sup>{m.group(1)}</sup>", safe)


def source_grid(sources) -> None:
    if not sources:
        return
    st.markdown('<div class="rail-title">Sources</div>', unsafe_allow_html=True)
    cols = st.columns(2)
    for i, item in enumerate(sources):
        hit = item if isinstance(item, SearchHit) else SearchHit(
            id=item["id"], content=item["content"], metadata=item["metadata"], score=item["score"]
        )
        hit.metadata.setdefault("_rank", i + 1)
        with cols[i % 2]:
            domain = f"{hit.metadata.get('type','texte')} · p.{hit.metadata.get('page','?')} · {hit.score:.3f}"
            st.markdown(
                f'<div class="src" style="animation-delay:{i*70}ms"><div class="num">{i+1}</div>'
                f'<div class="dom">{escape(domain)}</div>'
                f'<div class="snip">{escape(truncate(hit.content, 145)).replace(chr(10), " ")}</div></div>',
                unsafe_allow_html=True,
            )
            image_path = hit.metadata.get("image_path")
            if image_path and Path(image_path).exists():
                st.image(image_path, width=190)


SECTIONS = ["Question", "Image", "Tickets", "Corpus"]
if "section" not in st.session_state:
    st.session_state.section = "Question"

# ------------------------------------------------------------------ Composeur (toujours en haut)
st.markdown('<div class="composer-label">Poser une question au corpus</div>', unsafe_allow_html=True)
st.text_input(
    "Question", key="chat_box",
    placeholder="Ex. : Selon le document, que signifie ce voyant orange ?",
    label_visibility="collapsed",
)
st.button("Envoyer", type="primary", on_click=queue_question)
st.write("")

# ------------------------------------------------------------------ Navigation + contenu
nav_col, content_col = st.columns([1.7, 8.3], gap="large")

with nav_col:
    st.markdown('<div class="rail-title">Navigation</div>', unsafe_allow_html=True)
    for section in SECTIONS:
        active = st.session_state.section == section
        if st.button(("● " if active else "○ ") + section, key="nav_" + section, use_container_width=True):
            st.session_state.section = section

with content_col:
    pending = st.session_state.pop("to_ask", None)
    if pending and manifest:
        if "messages" not in st.session_state:
            st.session_state.messages = []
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
        st.session_state.messages.append({"role": "assistant", "content": result["answer"], "sources": result["sources"]})

    section = st.session_state.section

    if section == "Question":
        st.markdown(f'<div class="rail-title">{len(st.session_state.get("messages", []))//2} échange(s)</div>', unsafe_allow_html=True)
        if not manifest:
            st.info("Construisez d'abord l'index depuis la barre latérale.")
        elif not st.session_state.get("messages"):
            st.markdown(
                '<div class="hint fade">Le corpus est prêt. Posez une question ci-dessus : la réponse '
                'sera rédigée par Qwen en local, avec ses références de page. '
                'Exemple : « Que signifie le voyant orange ? Consulte les interventions et prépare un ticket. »</div>',
                unsafe_allow_html=True,
            )
            for example in [
                "Que dit le document sur le mécanisme d'attention ?",
                "Contribution principale du Transformer ?",
            ]:
                if st.button("💡 " + example, key="ex_" + example[:10]):
                    st.session_state.to_ask = example
                    st.session_state.section = "Question"
        else:
            for msg in st.session_state.messages:
                if msg["role"] == "user":
                    st.markdown(f'<div class="question fade">{escape(msg["content"])}</div>', unsafe_allow_html=True)
                else:
                    st.markdown(f'<div class="answer fade">{render_citations(msg["content"])}</div>', unsafe_allow_html=True)
                    chips = "".join(
                        '<span class="chip"><b>[S{}]</b> {} · p.{}</span>'.format(
                            h.metadata.get("_rank", i + 1),
                            escape(str(h.metadata.get("type", "texte"))),
                            h.metadata.get("page", "?"),
                        )
                        for i, h in enumerate(msg.get("sources", []))
                    )
                    st.markdown(chips, unsafe_allow_html=True)
                    st.markdown(f'<div class="hint">Généré par {escape(SETTINGS.ollama_model)} · local</div>', unsafe_allow_html=True)
                    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
                    source_grid(msg.get("sources", []))
            if st.button("Effacer la conversation"):
                st.session_state.messages = []

    elif section == "Image":
        st.markdown('<div class="question fade">Analyse d\'une photographie</div>', unsafe_allow_html=True)
        st.markdown('<div class="hint">CLIP compare la photo aux figures indexées du PDF.</div>', unsafe_allow_html=True)
        image_file = st.file_uploader("Photographie", type=["png", "jpg", "jpeg"])
        if image_file and manifest:
            img_path = SETTINGS.data_dir / ("uploaded_image" + Path(image_file.name).suffix)
            img_path.write_bytes(image_file.getvalue())
            c1, c2 = st.columns([1, 2], gap="large")
            with c1:
                st.image(str(img_path), caption="Photo transmise")
            with c2:
                ctx = load_context()
                from maintidoc.images import describe_with_vlm, find_similar_images

                with st.spinner("Analyse CLIP…"):
                    description = describe_with_vlm(img_path, SETTINGS) or "Description VLM non configurée."
                    hits = find_similar_images(img_path, ctx.store, ctx.clip, ctx.text_embedder, SETTINGS, top_k=top_k, ctx=ctx)
                st.markdown(f'<div class="answer fade">{escape(description)}</div>', unsafe_allow_html=True)
                source_grid(hits)
        elif not manifest:
            st.info("Index absent.")

    elif section == "Tickets":
        from maintidoc.mcp_client import MaintenanceMCPClient
        from maintidoc.workflow import Command, build_graph

        st.markdown('<div class="question fade">Historique & tickets</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="hint">Étape 3 : serveur MCP de démonstration, workflow LangGraph et '
            'validation humaine. Aucun ticket n\'est créé sans approbation explicite.</div>',
            unsafe_allow_html=True,
        )

        user = st.text_input("Identité applicative", value=st.session_state.get("step3_user", "tech-demo"))
        st.session_state.step3_user = user
        equipment = st.text_input("Identifiant de l'équipement", value="P-101")
        title = st.text_input("Titre du ticket", value="Vérification du voyant orange")
        description = st.text_area("Description", value="Contrôle du connecteur du capteur de température.")

        a, b = st.columns(2)
        with a:
            if st.button("Consulter l'historique", use_container_width=True):
                with st.spinner("Appel MCP…"):
                    client = MaintenanceMCPClient(user=user)
                    history = client.history(equipment)
                    tickets = client.open_tickets(equipment)
                st.session_state.step3_lookup = {
                    "equipment": equipment.strip().upper(),
                    "history": history,
                    "tickets": tickets,
                }
                st.session_state.step3_pending = False
        with b:
            if st.button("Préparer le ticket", use_container_width=True):
                with st.spinner("Workflow LangGraph…"):
                    graph = build_graph(MaintenanceMCPClient(user=user))
                    thread = uuid.uuid4().hex
                    question = (
                        f"Consulte l'historique de {equipment}, prépare un ticket : {title}. {description}"
                    )
                    state = graph.invoke(
                        {
                            "question": question,
                            "equipment_id": equipment,
                            "title": title,
                            "description": description,
                            "user": user,
                        },
                        {"configurable": {"thread_id": thread}},
                    )
                st.session_state.step3_graph = graph
                st.session_state.step3_thread = thread
                st.session_state.step3_state = state
                st.session_state.step3_pending = bool(state.get("__interrupt__"))
                st.session_state.step3_final = None

        lookup = st.session_state.get("step3_lookup")
        if lookup:
            st.markdown('<div class="rail-title">Interventions</div>', unsafe_allow_html=True)
            history = lookup["history"]
            if history.get("status") == "ok":
                for item in history.get("history", []):
                    st.markdown(f"- **{item['date']}** · {escape(item['action'])} · *{escape(item['by'])}*")
            else:
                st.warning(history.get("reason", "Historique indisponible."))
            tickets = lookup["tickets"]
            ouverts = tickets.get("tickets", []) if tickets.get("status") == "ok" else []
            st.markdown(
                "**Tickets ouverts :** "
                + (", ".join(f"{t['id']} : {escape(t['title'])}" for t in ouverts) or "aucun")
            )
            if tickets.get("status") != "ok":
                st.warning(tickets.get("reason", "Tickets indisponibles."))

        if st.session_state.get("step3_pending"):
            state = st.session_state.step3_state
            draft = state.get("draft", {})
            st.markdown(
                f'<div class="ticket"><b>Brouillon · {escape(draft.get("equipment_id", ""))}</b><br>'
                f'ID (idempotent) : <b>{escape(state.get("ticket_id", ""))}</b><br>'
                f'Titre : {escape(draft.get("title", ""))}<br>'
                f'Description : {escape(draft.get("description", ""))}</div>',
                unsafe_allow_html=True,
            )
            with st.expander("Token d'approbation (lié au contenu exact et à l'utilisateur)"):
                st.code(state.get("approval_token", ""), language="text")
            checked = st.checkbox("J'ai vérifié le contenu exact ci-dessus")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("Approuver et créer le ticket", disabled=not checked, use_container_width=True):
                    final = st.session_state.step3_graph.invoke(
                        Command(resume={"approved": True, "user": user}),
                        {"configurable": {"thread_id": st.session_state.step3_thread}},
                    )
                    st.session_state.step3_final = final["result"]
                    st.session_state.step3_pending = False
                    st.rerun()
            with c2:
                if st.button("Refuser et annuler", use_container_width=True):
                    final = st.session_state.step3_graph.invoke(
                        Command(resume={"approved": False, "user": user}),
                        {"configurable": {"thread_id": st.session_state.step3_thread}},
                    )
                    st.session_state.step3_final = final["result"]
                    st.session_state.step3_pending = False
                    st.rerun()

        final = st.session_state.get("step3_final")
        if final:
            ticket = final.get("ticket", {})
            if ticket.get("status") == "ok":
                created = ticket.get("ticket", {})
                st.success(
                    f"Ticket {created.get('id')} {'déjà existant (idempotence)' if ticket.get('duplicate') else 'créé'} "
                    f"après validation humaine — {escape(created.get('equipment_id', ''))}."
                )
            elif ticket.get("status") == "cancelled":
                st.info("Approbation annulée : aucun ticket créé.")
            else:
                st.error(ticket.get("reason", "Création refusée par le serveur MCP."))
            for note in final.get("notes", []):
                st.caption(note)

    else:  # Corpus
        st.markdown('<div class="question fade">Corpus & index</div>', unsafe_allow_html=True)
        if manifest:
            st.markdown(
                f'<div class="hint">Document : <b>{escape(str(manifest["pdf"]))}</b> · '
                f'stockage : <b>{manifest["backend"]}</b> · dimensions : <b>{manifest["dim"]}</b></div>',
                unsafe_allow_html=True,
            )
            if st.button("Charger des échantillons"):
                ctx = load_context()
                for typ in ["texte", "tableau", "image"]:
                    st.markdown(f"**{typ}**")
                    hits = ctx.store.query(ctx.embed_query("maintenance procédure équipement"), top_k=2, where=ctx.where({"type": typ}))
                    source_grid(hits)
            with st.expander("Manifeste JSON"):
                st.json(manifest)
        else:
            st.info("Index absent.")

st.markdown(
    '<div class="foot">MAINTiDOC · sources vérifiables · aucun pilotage · validation humaine obligatoire</div>',
    unsafe_allow_html=True,
)
