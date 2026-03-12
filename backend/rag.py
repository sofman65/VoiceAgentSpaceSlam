"""Brain: retrieval + grounded answer generation."""

from functools import lru_cache

from openai import OpenAI

from backend.config import require_rag_settings
from backend.errors import ProviderServiceError
from backend.weaviate_setup import get_client


@lru_cache
def get_openai_client() -> OpenAI:
    settings = require_rag_settings()
    return OpenAI(api_key=settings.openai_api_key)


def embed(text: str) -> list[float]:
    """Turn a query into an embedding for vector search."""
    settings = require_rag_settings()
    try:
        r = get_openai_client().embeddings.create(
            model=settings.openai_embed_model,
            input=text,
        )
    except Exception as exc:
        raise ProviderServiceError("OpenAI embedding request failed.") from exc
    return r.data[0].embedding


def retrieve(query: str) -> list[dict]:
    """Fetch the closest matching chunks from Weaviate."""
    settings = require_rag_settings()
    qvec = embed(query)
    wv = get_client()
    try:
        col = wv.collections.get(settings.weaviate_class)
        res = col.query.near_vector(
            near_vector=qvec,
            limit=settings.top_k,
            return_properties=["source", "chunk"],
        )
        out: list[dict] = []
        for o in res.objects:
            props = o.properties or {}
            out.append({
                "source": props.get("source", ""),
                "chunk": props.get("chunk", ""),
            })
        return out
    except Exception as exc:
        raise ProviderServiceError("Weaviate retrieval failed.") from exc
    finally:
        wv.close()


def answer(query: str) -> tuple[str, list[dict]]:
    """Retrieve context and generate a concise grounded answer."""
    settings = require_rag_settings()
    hits = retrieve(query)
    if not hits:
        return "I don't know based on the current knowledge base.", []

    context = "\n\n".join(
        [f"[{i+1}] ({h['source']})\n{h['chunk']}" for i, h in enumerate(hits)]
    )[:12000]

    prompt = f"""You are a precise assistant.
Use the provided context to answer. If the answer is not in context, say you don't know.

Context:
{context}

User question:
{query}
"""

    try:
        r = get_openai_client().chat.completions.create(
            model=settings.openai_chat_model,
            messages=[
                {"role": "system", "content": "Answer concisely, with engineering clarity."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
    except Exception as exc:
        raise ProviderServiceError("OpenAI answer generation failed.") from exc

    message = (r.choices[0].message.content or "").strip()
    if not message:
        message = "I don't know based on the current knowledge base."
    return message, hits


def format_sources(hits: list[dict], top_n: int = 3, max_chars: int = 280) -> list[dict]:
    """UI-friendly sources: [{rank, source, snippet}]"""
    out: list[dict] = []
    for i, h in enumerate((hits or [])[:top_n]):
        src = (h.get("source") or "").strip()
        chunk = (h.get("chunk") or "").strip().replace("\n", " ")
        if len(chunk) > max_chars:
            chunk = chunk[: max_chars - 1] + "…"
        out.append({"rank": i + 1, "source": src, "snippet": chunk})
    return out
