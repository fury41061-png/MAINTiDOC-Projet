"""L'agent et ses outils.

J'ai donné cinq outils à LangChain : chercher dans le texte, dans les tableaux,
dans les images, partout, et demander les stats de l'index. Comme ça c'est lui
qui décide où regarder selon la question. S'il n'y arrive pas, je retombe sur
la boucle d'outils d'Ollama, puis sur le RAG direct.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from pydantic import BaseModel, Field

from .config import Settings
from .indexer import IndexContext
from .rag import NO_ANSWER, ollama_reachable, rag_answer
from .utils import truncate

AGENT_PROMPT = """Tu es MAINTiDOC, assistant agentique pour techniciens de maintenance.

Tu disposes d'outils de recherche dans un corpus documentaire. Règles :
- Utilise toujours au moins un outil pour répondre à une question documentaire.
- Utilise search_images pour les questions sur des photos/schémas/voyants,
  search_tables pour les valeurs chiffrées, search_text pour la théorie/procédures,
  search_all pour une vue d'ensemble.
- Cite les références [S1], [S2] fournies par les outils.
- Si les outils ne donnent pas la réponse, dis : « Je ne dispose pas de cette information
  dans les documents indexés. » Ne invente jamais.
- Réponds en français, de façon concise. Tu ne pilotes aucun équipement."""


class SearchArgs(BaseModel):
    query: str = Field(description="Requête de recherche en français")
    k: int = Field(default=5, ge=1, le=12, description="Nombre de passages à récupérer")


class StatsArgs(BaseModel):
    pass


def _format_hits(hits) -> str:
    if not hits:
        return "Aucun résultat."
    lines = []
    for hit in hits:
        lines.append(
            f"[S{hit.metadata.get('_rank')}] {hit.label} (similarité {hit.score:.3f})\n{truncate(hit.content, 500)}"
        )
    return "\n\n".join(lines)


class MaintiDocAgent:
    def __init__(self, ctx: IndexContext):
        self.ctx = ctx
        self.settings: Settings = ctx.settings
        self.tool_calls: list[dict[str, Any]] = []

    # ---- Les outils. Je trace chaque appel pour l'afficher dans l'interface. ----
    def search_text(self, query: str, k: int = 5) -> str:
        from .rag import retrieve

        hits = retrieve(query, self.ctx, top_k=k, where={"type": "texte"})
        self.tool_calls.append({"tool": "search_text", "query": query, "hits": len(hits)})
        return _format_hits(hits)

    def search_tables(self, query: str, k: int = 5) -> str:
        from .rag import retrieve

        hits = retrieve(query, self.ctx, top_k=k, where={"type": "tableau"})
        self.tool_calls.append({"tool": "search_tables", "query": query, "hits": len(hits)})
        return _format_hits(hits)

    def search_images(self, query: str, k: int = 5) -> str:
        from .rag import retrieve

        hits = retrieve(query, self.ctx, top_k=k, where={"type": "image"})
        self.tool_calls.append({"tool": "search_images", "query": query, "hits": len(hits)})
        return _format_hits(hits)

    def search_all(self, query: str, k: int = 5) -> str:
        from .rag import retrieve

        hits = retrieve(query, self.ctx, top_k=k)
        self.tool_calls.append({"tool": "search_all", "query": query, "hits": len(hits)})
        return _format_hits(hits)

    def index_stats(self) -> str:
        data = dict(self.ctx.manifest)
        data["backend"] = self.ctx.store.backend_name
        self.tool_calls.append({"tool": "index_stats"})
        return json.dumps(data, ensure_ascii=False)

    # ---- Les deux façons d'accéder aux outils (LangChain / Ollama) ----
    def _registry(self) -> dict[str, Callable[..., str]]:
        return {
            "search_text": self.search_text,
            "search_tables": self.search_tables,
            "search_images": self.search_images,
            "search_all": self.search_all,
            "index_stats": self.index_stats,
        }

    def _descriptions(self) -> dict[str, str]:
        return {
            "search_text": "Recherche des passages de texte technique (procédures, théorie).",
            "search_tables": "Recherche des tableaux et valeurs chiffrées du document.",
            "search_images": "Recherche des images, schémas et photographies indexés.",
            "search_all": "Recherche dans tous les types de passages (texte, tableaux, images).",
            "index_stats": "Statistiques du corpus indexé (nombre de pages, images, tableaux).",
        }

    # ---- LangChain ----
    def _run_langchain(self, question: str) -> str | None:
        try:
            from langchain_core.messages import HumanMessage
            from langchain_core.tools import StructuredTool
            from langchain_ollama import ChatOllama

            try:
                from langchain.agents import create_agent
            except ImportError:
                return None

            registry = self._registry()
            descriptions = self._descriptions()
            tools = []
            for name, func in registry.items():
                schema = StatsArgs if name == "index_stats" else SearchArgs
                tools.append(StructuredTool.from_function(
                    func=func, name=name, description=descriptions[name], args_schema=schema,
                ))

            llm = ChatOllama(
                model=self.settings.ollama_model,
                base_url=self.settings.ollama_host,
                temperature=self.settings.temperature,
            )
            agent = create_agent(model=llm, tools=tools, system_prompt=AGENT_PROMPT)
            result = agent.invoke(
                {"messages": [HumanMessage(content=question)]},
                config={"recursion_limit": 12},
            )
            messages = result.get("messages", [])
            # Si le modèle a répondu sans appeler d'outil, ce n'est pas du RAG :
            # on laisse le repli Ollama faire une vraie recherche.
            if not any(getattr(m, "type", "") == "tool" for m in messages):
                return None
            for message in reversed(messages):
                content = getattr(message, "content", "")
                if content and getattr(message, "type", "") == "ai":
                    return str(content)
            return None
        except Exception:
            return None

    # ---- Repli : Ollama appelle les outils directement ----
    def _run_ollama_native(self, question: str) -> str | None:
        if not ollama_reachable(self.settings):
            return None
        try:
            import ollama

            specs = []
            for name, description in self._descriptions().items():
                if name == "index_stats":
                    schema = {"type": "object", "properties": {}}
                else:
                    schema = {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Requête en français"},
                            "k": {"type": "integer", "description": "Nombre de résultats", "default": 5},
                        },
                        "required": ["query"],
                    }
                specs.append({"type": "function", "function": {
                    "name": name, "description": description, "parameters": schema,
                }})

            messages: list[dict[str, Any]] = [
                {"role": "system", "content": AGENT_PROMPT},
                {"role": "user", "content": question},
            ]
            registry = self._registry()
            for _ in range(6):
                response = ollama.chat(
                    model=self.settings.ollama_model,
                    messages=messages,
                    tools=specs,
                    options={"temperature": self.settings.temperature},
                )
                message = response.get("message", {})
                calls = message.get("tool_calls") or []
                # qwen3 renvoie parfois l'appel d'outil comme JSON dans le texte
                # au lieu du champ tool_calls : on le reconnaît quand même.
                if not calls:
                    raw = (message.get("content") or "").strip()
                    if raw.startswith("{"):
                        try:
                            obj = json.loads(raw)
                            if isinstance(obj, dict) and "name" in obj:
                                calls = [{"function": {
                                    "name": obj["name"],
                                    "arguments": obj.get("arguments") or {},
                                }}]
                        except json.JSONDecodeError:
                            pass
                if not calls:
                    content = (message.get("content") or "").strip()
                    return content or None
                messages.append(message)
                for call in calls:
                    fn = call.get("function", {})
                    name = fn.get("name", "")
                    args = fn.get("arguments") or {}
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except json.JSONDecodeError:
                            args = {}
                    result = registry.get(name, lambda **_: "Outil inconnu.")(**args)
                    messages.append({"role": "tool", "content": str(result)})
            return "Nombre maximal d'appels d'outils atteint."
        except Exception:
            return None

    # ---- Ce qu'appelle l'interface ----
    def run(self, question: str) -> dict[str, Any]:
        """Lance l'agent. Si ça foire, on retombe sur le RAG direct."""
        self.tool_calls = []
        answer = self._run_langchain(question)
        mode = "langchain"
        if not answer:
            answer = self._run_ollama_native(question)
            mode = "ollama-tools"
        if not answer:
            fallback = rag_answer(question, self.ctx)
            return {
                "answer": fallback["answer"],
                "sources": fallback["sources"],
                "mode": "rag-direct",
                "tool_calls": self.tool_calls,
            }
        return {
            "answer": answer,
            "sources": [],
            "mode": mode,
            "tool_calls": self.tool_calls,
        }
