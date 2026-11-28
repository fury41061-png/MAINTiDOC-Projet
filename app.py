"""MAINTiDOC — interface inspiree du systeme Perplexity.

Papier chaud, encre noire, un seul accent turquoise, reponse en premier plan,
citations integrees et cartes de sources discretes.

Lancement : streamlit run app.py
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st

from maintidoc.config import get_settings
from maintidoc.utils import SearchHit, read_json, truncate

st.set_page_config(page_title="MAINTiDOC — assistant documentaire", page_icon="🧰", layout="wide")

# ------------------------------------------------------------------ Style (reference : Perplexity)
st.markdown(
    """
    <style>
    :root{
      --paper:#fbfaf4; --ink:#121516; --teal:#20808d; --teal-deep:#13343b;
      --surface:#ffffff; --soft:#f4f3ee; --line:#e3e2db; --muted:#5f6567;
      --teal-pale:#eaf4f5;
    }
    html,body,[class*="css"]{font-family:Inter,ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;}
    .block-container{max-width:1180px;padding-top:2.2rem;padding-bottom:3rem;}
    .stApp{background:var(--paper);}
    h1,h2,h3,h4{color:var(--ink);font-weight:600;letter-spacing:-.01em;}

    /* Bandeau sobre : mot a mot */
    .topbar{display:flex;align-items:baseline;justify-content:space-between;border-bottom:1px solid var(--line);
            padding-bottom:14px;margin-bottom:22px;}
    .wordmark{font-size:30px;font-weight:600;letter-spacing:-.03em;color:var(--ink);}
    .wordmark span{color:var(--teal);}
    .tagline{font-size:12px;color:var(--muted);letter-spacing:.01em;}

    /* Composer */
    .ask{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:14px 16px;
         box-shadow:0 1px 2px rgba(18,21,22,.03);}
    .ask-label{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em;font-weight:600;margin-bottom:8px;}

    /* Reponse */
    .question{font-size:20px;font-weight:600;line-height:1.35;color:var(--ink);margin:26px 0 12px;}
    .answer{font-size:15px;line-height:1.7;color:var(--ink);max-width:68ch;}
    .answer sup{color:var(--teal);font-weight:600;font-size:11px;margin-left:2px;vertical-align:super;}
    .meta{font-size:11px;color:var(--muted);margin-top:12px;}
    .rail-title{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);font-weight:600;margin-bottom:10px;}

    /* Cartes de source */
    .src{display:flex;gap:9px;background:var(--surface);border:1px solid var(--line);border-radius:9px;
         padding:10px 11px;margin-bottom:8px;}
    .src .num{width:20px;height:20px;flex:0 0 20px;border-radius:6px;background:var(--teal-pale);color:var(--teal);
              font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center;}
    .src .body{flex:1;min-width:0;}
    .src .dom{font-size:10.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;}
    .src .snip{font-size:11.5px;color:var(--ink);line-height:1.45;margin-top:3px;}

    /* Chips */
    .chip{display:inline-block;border:1px solid var(--line);background:var(--surface);border-radius:999px;
          padding:5px 11px;font-size:11.5px;color:var(--muted);margin:0 6px 6px 0;}
    .chip b{color:var(--teal);font-weight:700;}

    /* Divers */
    .card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:13px 15px;}
    .hint{font-size:12px;color:var(--muted);line-height:1.65;}
    .ok{color:var(--teal);font-weight:600;font-size:11.5px;}
    .warn{color:#9b6c22;font-weight:600;font-size:11.5px;}
    .ticket{background:#fffaf1;border:1px dashed #c9b28a;border-radius:10px;padding:14px;font-size:12.5px;line-height:1.6;}
    .foot{margin-top:30px;border-top:1px solid var(--line);padding-top:12px;text-align:center;
          font-size:10.5px;color:var(--muted);}
    .stTabs [data-baseweb="tab-list"]{border-bottom:1px solid var(--line);gap:18px;background:none;padding:0;}
    .stTabs [data-baseweb="tab"]{background:none !important;border-radius:0 !important;padding:8px 2px 10px !important;
        font-size:13px;color:var(--muted);border-bottom:2px solid transparent;}
    .stTabs [aria-selected="true"]{color:var(--teal) !important;border-bottom-color:var(--teal) !important;box-shadow:none !important;}
    .stButton>button{border-radius:9px;font-size:12.5px;border:1px solid var(--line);background:var(--surface);color:var(--ink);}
    .stButton>button[kind="primary"]{background:var(--teal) !important;color:#fff !important;border:none !important;}
    .stTextInput>div>div>input{border-radius:10px;border-color:var(--line);background:var(--surface);font-size:14px;}
    .stTextInput>div>div>input:focus{border-color:var(--teal);box-shadow:0 0 0 2px var(--teal-pale);}
    [data-testid="stSidebar"]{background:var(--paper) !important;border-right:1px solid var(--line);}
    [data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3{font-size:13px;text-transform:uppercase;
        letter-spacing:.08em;color:var(--muted) !important;font-weight:600;}
    </style>
    """,
    unsafe_allow_html=True,
)

SETTINGS = get_settings()
SETTINGS.ensure_dirs()

st.markdown(
    """
    <div class="topbar">
      <div><div class="wordmark">mainti<span>doc</span></div>
      <div class="tagline">Assistant documentaire pour techniciens de maintenance · réponses sourcées</div></div>
      <div class="tagline">Qwen 1.7B · local</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ Sidebar
with st.sidebar:
    st.markdown("### Corpus")
    uploaded = st.file_uploader("Déposer un PDF", type=["pdf"])
    active_pdf = SETTINGS.data_dir / "uploaded.pdf" if uploaded is not None else SETTINGS.pdf_path
    if uploaded is not None:
        active_pdf.write_bytes(uploaded.getvalue())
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
    mode = st.radio("Mode", ["Agent (LangChain)", "RAG direct"])
    top_k = st.slider("Passages récupérés", 1, 10, SETTINGS.top_k)
    filter_type = st.selectbox("Type de source", ["Tous", "texte", "tableau", "image"])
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
        f'<p class="hint"><span class="ok">●</span> {manifest["total"]} passages · '
        f'{manifest["text_chunks"]} textes · {manifest["tables"]} tableaux · {manifest["images"]} images '
        f'· {manifest["backend"]} · {escape(str(manifest["pdf"]))}</p>',
        unsafe_allow_html=True,
    )
else:
    st.markdown('<p class="hint"><span class="warn">●</span> Aucun index — cliquez sur « Construire l\'index ».</p>', unsafe_allow_html=True)


@st.cache_resource(show_spinner="Chargement du moteur…")
def load_context():
    from maintidoc.indexer import get_context

    return get_context(SETTINGS)


def queue_question() -> None:
    value = st.session_state.get("chat_box", "").strip()
    if value:
        st.session_state.to_ask = value
        st.session_state.chat_box = ""


def render_citations(text: str) -> str:
    """Transforme [S1] en exposition turquoise, comme une citation inline."""
    safe = escape(text)
    return re.sub(r"\[S(\d+)\]", lambda m: f"<sup>{m.group(1)}</sup>", safe)


def source_rail(sources) -> None:
    if not sources:
        return
    st.markdown('<div class="rail-title">Sources</div>', unsafe_allow_html=True)
    for rank, item in enumerate(sources, start=1):
        hit = item if isinstance(item, SearchHit) else SearchHit(
            id=item["id"], content=item["content"], metadata=item["metadata"], score=item["score"]
        )
        hit.metadata.setdefault("_rank", rank)
        domain = f"{hit.metadata.get('type','texte')} · p.{hit.metadata.get('page','?')}"
        st.markdown(
            f'<div class="src"><div class="num">{rank}</div><div class="body">'
            f'<div class="dom">{escape(domain)} · {hit.score:.3f}</div>'
            f'<div class="snip">{escape(truncate(hit.content, 150)).replace(chr(10), " ")}</div>'
            f"</div></div>",
            unsafe_allow_html=True,
        )
        image_path = hit.metadata.get("image_path")
        if image_path and Path(image_path).exists():
            st.image(image_path, width=210)


tab_chat, tab_img, tab_ticket, tab_corpus = st.tabs(["Question", "Image", "Historique & tickets", "Corpus"])

# ------------------------------------------------------------------ Question
with tab_chat:
    if not manifest:
        st.info("Construisez d'abord l'index depuis la barre latérale.")
    else:
        if "messages" not in st.session_state:
            st.session_state.messages = []

        st.markdown('<div class="rail-title">Posez votre question</div>', unsafe_allow_html=True)
        st.text_input(
            "Question", key="chat_box",
            placeholder="Ex. : Selon le document, que signifie ce voyant orange ?",
            label_visibility="collapsed",
        )
        st.button("Envoyer", type="primary", on_click=queue_question)

        st.write("")
        for example in [
            "Que dit le document sur le mécanisme d'attention ?",
            "Contribution principale du Transformer ?",
        ]:
            if st.button("💡 " + example, key="ex_" + example[:10]):
                st.session_state.to_ask = example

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
            st.session_state.messages.append(
                {"role": "assistant", "content": result["answer"], "sources": result["sources"]}
            )

        for msg in st.session_state.messages:
            if msg["role"] == "user":
                st.markdown(f'<div class="question">{escape(msg["content"])}</div>', unsafe_allow_html=True)
            else:
                answer_col, rail_col = st.columns([3, 1], gap="large")
                with answer_col:
                    st.markdown(f'<div class="answer">{render_citations(msg["content"])}</div>', unsafe_allow_html=True)
                    chips = "".join(
                        '<span class="chip"><b>[S{}]</b> {} · p.{}</span>'.format(
                            h.metadata.get("_rank", i + 1),
                            escape(str(h.metadata.get("type", "texte"))),
                            h.metadata.get("page", "?"),
                        )
                        for i, h in enumerate(msg.get("sources", []))
                    )
                    st.markdown(chips, unsafe_allow_html=True)
                    st.markdown(f'<div class="meta">Généré par {escape(SETTINGS.ollama_model)} · local</div>', unsafe_allow_html=True)
                with rail_col:
                    source_rail(msg.get("sources", []))

        if st.session_state.messages:
            if st.button("Effacer la conversation"):
                st.session_state.messages = []

# ------------------------------------------------------------------ Image
with tab_img:
    st.markdown('<p class="hint">Déposez une photographie de panneau ou de schéma. CLIP retrouvera les figures similaires du corpus.</p>', unsafe_allow_html=True)
    image_file = st.file_uploader("Photographie", type=["png", "jpg", "jpeg"])
    if image_file and manifest:
        img_path = SETTINGS.data_dir / ("uploaded_image" + Path(image_file.name).suffix)
        img_path.write_bytes(image_file.getvalue())
        col1, col2 = st.columns([1, 2], gap="large")
        with col1:
            st.image(str(img_path), caption="Photo transmise")
        with col2:
            ctx = load_context()
            from maintidoc.images import describe_with_vlm, find_similar_images

            with st.spinner("Analyse CLIP…"):
                description = describe_with_vlm(img_path, SETTINGS) or "Description VLM non configurée."
                hits = find_similar_images(img_path, ctx.store, ctx.clip, ctx.text_embedder, SETTINGS, top_k=top_k)
            st.markdown(f'<div class="answer">{escape(description)}</div>', unsafe_allow_html=True)
            source_rail(hits)
    elif not manifest:
        st.info("Index absent.")

# ------------------------------------------------------------------ Historique & tickets
with tab_ticket:
    st.markdown('<p class="hint">Simulation du serveur MCP de l\'étape 3. Aucun ticket n\'est créé sans validation humaine explicite.</p>', unsafe_allow_html=True)
    HISTORY = {
        "P-101": [("2026-11-12", "Remplacement capteur température", "Karim"),
                  ("2026-10-28", "Voyant orange — serrage connecteur", "Salma")],
        "P-205": [("2026-11-20", "Contrôle périodique du panneau", "Assaad")],
    }
    OPEN = {"P-101": ["TK-0042 : contrôle du voyant (ouvert)"], "P-205": []}
    equipment = st.text_input("Identifiant de l'équipement", value="P-101")
    a, b = st.columns(2)
    with a:
        if st.button("Consulter l'historique", use_container_width=True):
            st.session_state.equip = equipment
    with b:
        if st.button("Préparer un ticket", use_container_width=True):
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
        st.markdown('<div class="rail-title">Interventions</div>', unsafe_allow_html=True)
        for date, action, who in HISTORY.get(e, []):
            st.markdown(f"- **{date}** · {action} · *{who}*")
        st.markdown("**Tickets ouverts :** " + (", ".join(OPEN.get(e, [])) or "aucun"))

    if st.session_state.get("draft"):
        d = st.session_state.draft
        ticket_id = "TK-" + hashlib.sha256((d["equipment"] + d["title"]).encode()).hexdigest()[:6].upper()
        st.markdown(
            f'<div class="ticket"><b>Brouillon · {escape(d["equipment"])}</b><br>'
            f'ID (idempotent) : <b>{ticket_id}</b><br>Titre : {escape(d["title"])}<br>'
            f'Description : {escape(d["description"])}<br>Préparé le {d["created"]}</div>',
            unsafe_allow_html=True,
        )
        token = st.text_input("Token d'approbation humaine", type="password")
        if st.button("Approuver et créer le ticket"):
            if token.strip():
                st.session_state.approved = True
            else:
                st.warning("Un token d'approbation est requis.")
        if st.session_state.get("approved"):
            st.success(f"Ticket {ticket_id} créé (simulation) après validation humaine.")

# ------------------------------------------------------------------ Corpus
with tab_corpus:
    if manifest:
        if st.button("Charger des échantillons"):
            ctx = load_context()
            for typ in ["texte", "tableau", "image"]:
                st.markdown(f"**{typ}**")
                hits = ctx.store.query(ctx.embed_query("maintenance procédure équipement"), top_k=2, where={"type": typ})
                source_rail(hits)
        with st.expander("Manifeste JSON"):
            st.json(manifest)
    else:
        st.info("Index absent.")

st.markdown(
    '<div class="foot">MAINTiDOC · réponses fondées sur des sources vérifiables · '
    "aucun pilotage d'équipement · validation humaine obligatoire</div>",
    unsafe_allow_html=True,
)
