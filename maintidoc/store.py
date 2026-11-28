"""La base vectorielle.

Cible du projet : PGVector. Mais comme Docker n'était pas installé chez moi,
j'ai aussi écrit Chroma et un stockage local en npz. Les trois classes ont la
même interface, donc le reste du code ne sait pas laquelle est utilisée.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .config import Settings
from .utils import SearchHit, read_json, write_json


class BaseStore:
    backend_name = "base"

    def upsert(self, records: list[dict[str, Any]]) -> None:
        raise NotImplementedError

    def query(self, vector: list[float], top_k: int = 5, where: dict | None = None) -> list[SearchHit]:
        raise NotImplementedError

    def delete_by_doc(self, doc_id: str) -> None:
        raise NotImplementedError

    def count(self) -> int:
        raise NotImplementedError

    def stats(self) -> dict[str, Any]:
        return {"backend": self.backend_name, "chunks": self.count()}


class PgVectorStore(BaseStore):
    """PostgreSQL + l'extension pgvector. C'est la version "projet"."""

    backend_name = "pgvector"

    def __init__(self, dsn: str, dim: int):
        import psycopg
        from psycopg.conninfo import make_conninfo
        from pgvector.psycopg import register_vector

        self.dsn = dsn
        self.dim = dim
        # Sans ça, quand Postgres n'est pas lancé, la connexion bloque pendant
        # un temps fou avant de tomber sur le repli. 3 secondes suffisent.
        conninfo = make_conninfo(dsn, connect_timeout=3)
        self.conn = psycopg.connect(conninfo)
        self.conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(self.conn)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS maintidoc_chunks (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                embedding vector NOT NULL,
                metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
                doc_id TEXT NOT NULL
            )
        """)
        self.conn.execute("CREATE INDEX IF NOT EXISTS maintidoc_doc_idx ON maintidoc_chunks (doc_id)")
        self.conn.commit()

    def upsert(self, records: list[dict[str, Any]]) -> None:
        with self.conn.cursor() as cur:
            for rec in records:
                cur.execute(
                    """
                    INSERT INTO maintidoc_chunks (id, content, embedding, metadata, doc_id)
                    VALUES (%s, %s, %s::vector, %s::jsonb, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        content = EXCLUDED.content,
                        embedding = EXCLUDED.embedding,
                        metadata = EXCLUDED.metadata,
                        doc_id = EXCLUDED.doc_id
                    """,
                    (
                        rec["id"], rec["content"], np.asarray(rec["embedding"], dtype=np.float32),
                        json.dumps(rec["metadata"], ensure_ascii=False), rec["metadata"]["doc_id"],
                    ),
                )
        self.conn.commit()

    def query(self, vector: list[float], top_k: int = 5, where: dict | None = None) -> list[SearchHit]:
        sql = """
            SELECT id, content, metadata, 1 - (embedding <=> %s::vector) AS score
            FROM maintidoc_chunks
        """
        params: list[Any] = [np.asarray(vector, dtype=np.float32)]
        if where:
            sql += " WHERE metadata @> %s::jsonb"
            params.append(json.dumps(where, ensure_ascii=False))
        sql += " ORDER BY embedding <=> %s::vector LIMIT %s"
        params.extend([np.asarray(vector, dtype=np.float32), top_k])
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return [
            SearchHit(id=str(r[0]), content=str(r[1]), metadata=r[2] if isinstance(r[2], dict) else json.loads(r[2]), score=float(r[3]))
            for r in rows
        ]

    def delete_by_doc(self, doc_id: str) -> None:
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM maintidoc_chunks WHERE doc_id = %s", (doc_id,))
        self.conn.commit()

    def count(self) -> int:
        with self.conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM maintidoc_chunks")
            return int(cur.fetchone()[0])


class ChromaStore(BaseStore):
    backend_name = "chroma"

    def __init__(self, path: Path, dim: int, collection_name: str = "maintidoc"):
        import chromadb

        path.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(path))
        self.collection = client.get_or_create_collection(
            name=collection_name, metadata={"hnsw:space": "cosine"}
        )

    def upsert(self, records: list[dict[str, Any]]) -> None:
        for start in range(0, len(records), 64):
            batch = records[start:start + 64]
            self.collection.upsert(
                ids=[r["id"] for r in batch],
                documents=[r["content"] for r in batch],
                embeddings=[r["embedding"] for r in batch],
                metadatas=[r["metadata"] for r in batch],
            )

    def query(self, vector: list[float], top_k: int = 5, where: dict | None = None) -> list[SearchHit]:
        kwargs: dict[str, Any] = {
            "query_embeddings": [vector],
            "n_results": max(1, min(top_k, max(1, self.count()))),
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where
        result = self.collection.query(**kwargs)
        ids = result["ids"][0] if result["ids"] else []
        docs = result["documents"][0] if result["documents"] else []
        metas = result["metadatas"][0] if result["metadatas"] else []
        dists = result["distances"][0] if result["distances"] else []
        return [
            SearchHit(id=i, content=d, metadata=m, score=float(1.0 - dist))
            for i, d, m, dist in zip(ids, docs, metas, dists)
        ]

    def delete_by_doc(self, doc_id: str) -> None:
        self.collection.delete(where={"doc_id": doc_id})

    def count(self) -> int:
        return self.collection.count()


class MemoryStore(BaseStore):
    """Repli sans service externe : les vecteurs sont dans data/index (npz + json).

    Un peu rustique mais ça marche et ça évite d'être bloqué par Docker.
    """

    backend_name = "memory"

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.records: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        payload_path = self.path.with_suffix(".json")
        vectors_path = self.path.with_suffix(".npz")
        if not (payload_path.exists() and vectors_path.exists()):
            return
        try:
            payload = read_json(payload_path)
            vectors = np.load(vectors_path)["vectors"]
            for rec, vec in zip(payload, vectors):
                rec["embedding"] = vec.tolist()
                self.records[rec["id"]] = rec
        except Exception:
            self.records = {}

    def _save(self) -> None:
        payload = [dict(r) for r in self.records.values()]
        vectors = np.asarray([r.pop("embedding") for r in payload], dtype=np.float32)
        write_json(self.path.with_suffix(".json"), payload)
        np.savez_compressed(self.path.with_suffix(".npz"), vectors=vectors)

    def upsert(self, records: list[dict[str, Any]]) -> None:
        for rec in records:
            self.records[rec["id"]] = rec
        self._save()

    def query(self, vector: list[float], top_k: int = 5, where: dict | None = None) -> list[SearchHit]:
        if not self.records:
            return []
        ids = [rid for rid, rec in self.records.items() if not where or all(
            rec["metadata"].get(k) == v for k, v in where.items()
        )]
        if not ids:
            return []
        matrix = np.asarray([self.records[i]["embedding"] for i in ids], dtype=np.float32)
        q = np.asarray(vector, dtype=np.float32)
        q = q / np.clip(np.linalg.norm(q), 1e-12, None)
        scores = matrix @ q
        order = np.argsort(-scores)[:top_k]
        return [
            SearchHit(id=ids[idx], content=self.records[ids[idx]]["content"],
                      metadata=self.records[ids[idx]]["metadata"], score=float(scores[idx]))
            for idx in order
        ]

    def delete_by_doc(self, doc_id: str) -> None:
        self.records = {rid: rec for rid, rec in self.records.items() if rec["metadata"].get("doc_id") != doc_id}
        self._save()

    def count(self) -> int:
        return len(self.records)


def get_store(settings: Settings, dim: int) -> BaseStore:
    """Choix automatique : PGVector, puis Chroma, puis le stockage local."""
    backend = settings.store_backend
    if backend in {"auto", "pgvector"} and settings.pgvector_dsn:
        try:
            return PgVectorStore(settings.pgvector_dsn, dim)
        except Exception as exc:
            if backend == "pgvector":
                print(f"[PGVector] Connexion impossible ({exc}) — repli sur le stockage local.")
    if backend in {"auto", "chroma"}:
        try:
            return ChromaStore(settings.chroma_path, dim)
        except ImportError:
            pass
        except Exception as exc:
            if backend == "chroma":
                print(f"[Chroma] Erreur ({exc}) — repli sur le stockage local.")
    return MemoryStore(settings.index_dir / "local_vectors")
