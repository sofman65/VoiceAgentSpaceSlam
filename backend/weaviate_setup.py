import weaviate
from weaviate.auth import AuthApiKey
from weaviate.collections.classes.config import DataType, Property

from backend.config import require_rag_settings


def _collection_names(existing: object) -> set[str]:
    if isinstance(existing, dict):
        return {str(name) for name in existing.keys()}
    if isinstance(existing, list):
        names: set[str] = set()
        for item in existing:
            name = getattr(item, "name", None)
            if name:
                names.add(str(name))
        return names
    return set()

def get_client():
    settings = require_rag_settings()
    return weaviate.connect_to_weaviate_cloud(
        cluster_url=settings.weaviate_url,
        auth_credentials=AuthApiKey(settings.weaviate_api_key),
    )

def ensure_schema():
    settings = require_rag_settings()
    client = get_client()
    try:
        existing = client.collections.list_all()
        if settings.weaviate_class in _collection_names(existing):
            return

        # We store our own vectors (OpenAI embeddings) => no vectorizer
        client.collections.create(
            name=settings.weaviate_class,
            properties=[
                Property(name="source", data_type=DataType.TEXT),
                Property(name="chunk", data_type=DataType.TEXT),
            ],
            vectorizer_config=None,
        )
    finally:
        client.close()


def reset_collection():
    settings = require_rag_settings()
    client = get_client()
    try:
        existing = client.collections.list_all()
        if settings.weaviate_class in _collection_names(existing):
            client.collections.delete(settings.weaviate_class)
    finally:
        client.close()
