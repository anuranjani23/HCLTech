import hashlib
import json
import os
from dataclasses import dataclass

import chromadb
import numpy as np
from chromadb.config import Settings
from chromadb.errors import InternalError

from .config import HISTORY, KNOWLEDGE

UNAVAILABLE_SEGMENT = "Error creating hnsw segment reader: Nothing found on disk"


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Record:
    id: str
    text: str
    fields: dict


class VectorStore:
    def __init__(self, config, encoder):
        config.db_dir.mkdir(parents=True, exist_ok=True)
        self.key = self._reference_key(config.db_dir / "reference.key")
        self.encoder = encoder
        self.config = config
        client = chromadb.PersistentClient(
            path=str(config.db_dir), settings=Settings(anonymized_telemetry=False)
        )
        self.collections = {
            name: client.get_or_create_collection(
                name,
                embedding_function=None,
                configuration={"hnsw": {"space": "cosine"}},
            )
            for name in (HISTORY, *KNOWLEDGE)
        }

    @staticmethod
    def _reference_key(path):
        try:
            with path.open("xb") as file:
                file.write(os.urandom(32))
        except FileExistsError:
            pass
        key = path.read_bytes()
        if len(key) != 32:
            raise RuntimeError("Invalid retrieval reference key")
        return key

    def sync(self, name, records, *, scope=None):
        collection = self.collections[name]
        if not records and scope is None:
            return {"updated": 0, "removed": 0}
        current = collection.get(
            ids=None if scope else [row.id for row in records],
            include=["documents", "metadatas"],
        )
        existing = dict(
            zip(current["ids"], zip(current["documents"], current["metadatas"]))
        )
        incoming = {record.id for record in records}
        stale = [
            key
            for key, (_, metadata) in existing.items()
            if scope and metadata.get("scope") == scope and key not in incoming
        ]
        for start in range(0, len(stale), self.config.batch_size):
            collection.delete(ids=stale[start : start + self.config.batch_size])

        changed = []
        metadata_only = []
        for record in records:
            metadata = {**record.fields, "encoder": self.config.model_name}
            old_text, old_metadata = existing.get(record.id, (None, {}))
            if old_metadata == metadata and old_text == record.text:
                continue
            if (
                old_text == record.text
                and old_metadata.get("encoder") == self.config.model_name
            ):
                metadata_only.append((record, metadata))
            else:
                changed.append((record, metadata))

        for start in range(0, len(metadata_only), self.config.batch_size):
            batch = metadata_only[start : start + self.config.batch_size]
            collection.update(
                ids=[row.id for row, _ in batch], metadatas=[meta for _, meta in batch]
            )
        # Templated synthetic complaints often share exactly the same passage.
        vectors = {}
        for start in range(0, len(changed), self.config.batch_size):
            batch = changed[start : start + self.config.batch_size]
            pending = list(
                dict.fromkeys(row.text for row, _ in batch if row.text not in vectors)
            )
            if pending:
                vectors.update(zip(pending, self.encoder.encode(pending)))
            collection.upsert(
                ids=[row.id for row, _ in batch],
                documents=[row.text for row, _ in batch],
                metadatas=[meta for _, meta in batch],
                embeddings=[vectors[row.text].tolist() for row, _ in batch],
            )
        return {"updated": len(changed) + len(metadata_only), "removed": len(stale)}

    def search(self, name, embedding, limit, *, where=None):
        collection = self.collections[name]
        if not collection.count():
            return {}
        try:
            result = collection.query(
                query_embeddings=[embedding.tolist()],
                n_results=min(collection.count(), limit),
                where=where,
                include=["distances"],
            )
        except InternalError as error:
            if UNAVAILABLE_SEGMENT not in str(error):
                raise
            # Chroma may report a missing HNSW segment immediately after writes
            # on Windows. Score the persisted, filtered unit vectors directly.
            ids, vectors = self._vectors(collection, where=where)
            if not ids:
                return {}
            similarities = vectors @ embedding
            order = sorted(
                range(len(ids)),
                key=lambda i: (-similarities[i], ids[i]),
            )
            return {
                ids[i]: float(np.clip(similarities[i], -1, 1)) for i in order[:limit]
            }
        return {
            key: max(-1.0, min(1.0, 1.0 - distance))
            for key, distance in zip(result["ids"][0], result["distances"][0])
        }

    def scores_for(self, name, embedding, ids):
        if not ids:
            return {}
        keys, vectors = self._vectors(self.collections[name], ids=list(ids))
        return {
            key: max(-1.0, min(1.0, float(vector @ embedding)))
            for key, vector in zip(keys, vectors)
        }

    def _vectors(self, collection, **filters):
        try:
            result = collection.get(**filters, include=["embeddings"])
            return result["ids"], result["embeddings"] if result["ids"] else ()
        except InternalError as error:
            if UNAVAILABLE_SEGMENT not in str(error):
                raise
            # Direct vector reads can hit the same segment reader. Metadata and
            # masked passages remain available, so re-encode only this selection.
            result = collection.get(**filters, include=["documents"])
            texts = result["documents"]
            unique = list(dict.fromkeys(texts))
            vectors = dict(zip(unique, self.encoder.encode(unique))) if unique else {}
            return result["ids"], np.asarray([vectors[text] for text in texts])

    def history(self):
        result = self.collections[HISTORY].get(include=["documents", "metadatas"])
        return {
            key: {
                **json.loads(meta["payload"]),
                "text_masked": text,
                "customer_key": meta["customer_key"],
                "transaction_key": meta["transaction_key"],
            }
            for key, text, meta in zip(
                result["ids"], result["documents"], result["metadatas"]
            )
        }

    def stored_record(self, name, key):
        result = self.collections[name].get(
            ids=[key], include=["documents", "metadatas"]
        )
        if not result["ids"]:
            return None
        return Record(key, result["documents"][0], result["metadatas"][0])
