"""Storage adapter.

MongoDB is the production store. An in-process store is available for unit
tests and for running the API without infrastructure; selecting it is an
explicit environment choice, never a silent fallback at runtime.
"""

from __future__ import annotations

import asyncio
import os
from copy import deepcopy
from typing import Any, Protocol

from pymongo import MongoClient

from ..config import base_url, param


class Store(Protocol):
    async def all(self, collection: str) -> list[dict[str, Any]]: ...

    async def get(self, collection: str, key: str, value: Any) -> dict[str, Any] | None: ...

    async def upsert(self, collection: str, key: str, doc: dict[str, Any]) -> None: ...

    async def delete(self, collection: str, key: str, value: Any) -> bool: ...

    async def replace_all(self, collection: str, docs: list[dict[str, Any]]) -> None: ...

    async def clear(self, collection: str) -> None: ...


class MemoryStore:
    def __init__(self) -> None:
        self._data: dict[str, dict[str, dict[str, Any]]] = {}

    def _bucket(self, collection: str) -> dict[str, dict[str, Any]]:
        return self._data.setdefault(collection, {})

    async def all(self, collection: str) -> list[dict[str, Any]]:
        return [deepcopy(doc) for doc in self._bucket(collection).values()]

    async def get(self, collection: str, key: str, value: Any) -> dict[str, Any] | None:
        doc = self._bucket(collection).get(str(value))
        return deepcopy(doc) if doc is not None else None

    async def upsert(self, collection: str, key: str, doc: dict[str, Any]) -> None:
        self._bucket(collection)[str(doc[key])] = deepcopy(doc)

    async def delete(self, collection: str, key: str, value: Any) -> bool:
        return self._bucket(collection).pop(str(value), None) is not None

    async def replace_all(self, collection: str, docs: list[dict[str, Any]]) -> None:
        self._data[collection] = {str(doc[key]): deepcopy(doc) for doc in docs}

    async def clear(self, collection: str) -> None:
        self._data[collection] = {}


class MongoStore:
    def __init__(self, uri: str, database: str) -> None:
        self._client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        self._db = self._client[database]

    def _collection(self, name: str):
        return self._db[name]

    async def all(self, collection: str) -> list[dict[str, Any]]:
        docs = await asyncio.to_thread(
            lambda: list(self._collection(collection).find({}, {"_id": 0}))
        )
        return docs

    async def get(self, collection: str, key: str, value: Any) -> dict[str, Any] | None:
        return await asyncio.to_thread(
            lambda: self._collection(collection).find_one({key: value}, {"_id": 0})
        )

    async def upsert(self, collection: str, key: str, doc: dict[str, Any]) -> None:
        await asyncio.to_thread(
            lambda: self._collection(collection).replace_one({key: doc[key]}, doc, upsert=True)
        )

    async def delete(self, collection: str, key: str, value: Any) -> bool:
        result = await asyncio.to_thread(
            lambda: self._collection(collection).delete_one({key: value})
        )
        return result.deleted_count > 0

    async def replace_all(self, collection: str, docs: list[dict[str, Any]]) -> None:
        def _replace() -> None:
            coll = self._collection(collection)
            coll.delete_many({})
            if docs:
                coll.insert_many(deepcopy(docs))

        await asyncio.to_thread(_replace)

    async def clear(self, collection: str) -> None:
        await asyncio.to_thread(lambda: self._collection(collection).delete_many({}))

    def close(self) -> None:
        self._client.close()


_store: Store | None = None


def driver() -> str:
    return os.environ.get("SAPIENT_DB_DRIVER", str(param("database", "driver", "mongo"))).lower()


def collection_names() -> dict[str, str]:
    return {
        "events": str(param("database", "events_collection", "school_events")),
        "staff": str(param("database", "staff_collection", "staff_directory")),
        "family": str(param("database", "family_collection", "family_directory")),
        "users": str(param("database", "users_collection", "users")),
        "gmail_seen": str(param("database", "gmail_seen_collection", "gmail_seen")),
    }


async def connect() -> Store:
    global _store
    if driver() == "memory":
        _store = MemoryStore()
    else:
        uri = base_url("database")
        database = os.environ.get(
            "MONGODB_DATABASE", str(param("database", "database_name", "nextgen"))
        )
        _store = MongoStore(uri, database)
    return _store


async def close() -> None:
    global _store
    if isinstance(_store, MongoStore):
        _store.close()
    _store = None


def store() -> Store:
    if _store is None:
        raise RuntimeError("Database store is not initialised")
    return _store
