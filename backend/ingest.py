import argparse
import hashlib
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from openai import OpenAI

from backend.config import require_rag_settings
from backend.errors import ProviderServiceError
from backend.utils import chunk_text
from backend.weaviate_setup import ensure_schema, get_client, reset_collection

SUPPORTED_EXTENSIONS = {".txt", ".md", ".mdx", ".rst"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Embed local docs into Weaviate.")
    parser.add_argument(
        "--docs-dir",
        default="data/docs",
        help="Directory containing source documents.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete the current collection before re-ingesting.",
    )
    return parser.parse_args()


def embed(oa: OpenAI, model: str, text: str) -> list[float]:
    try:
        r = oa.embeddings.create(model=model, input=text)
    except Exception as exc:
        raise ProviderServiceError("OpenAI embedding request failed during ingest.") from exc
    return r.data[0].embedding


def iter_files(docs_dir: Path) -> list[Path]:
    return sorted(
        path for path in docs_dir.glob("**/*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def make_source_label(path: Path) -> str:
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def make_chunk_uuid(source: str, chunk_index: int, chunk: str) -> str:
    digest = hashlib.sha1(chunk.encode("utf-8")).hexdigest()
    return str(uuid5(NAMESPACE_URL, f"{source}:{chunk_index}:{digest}"))


def main():
    args = parse_args()
    settings = require_rag_settings()

    docs_dir = Path(args.docs_dir).resolve()
    files = iter_files(docs_dir)
    if not files:
        print(f"No supported files found in {docs_dir}. Add .txt/.md/.mdx/.rst files and re-run.")
        return

    if args.reset:
        reset_collection()
    ensure_schema()

    oa = OpenAI(api_key=settings.openai_api_key)
    wv = get_client()
    try:
        col = wv.collections.get(settings.weaviate_class)

        total_chunks = 0
        total_files = 0
        for f in files:
            text = f.read_text(encoding="utf-8", errors="ignore")
            chunks = chunk_text(text)
            if not chunks:
                continue

            total_files += 1
            source = make_source_label(f)
            for chunk_index, ch in enumerate(chunks):
                vec = embed(oa, settings.openai_embed_model, ch)
                col.data.insert(
                    properties={"source": source, "chunk": ch},
                    uuid=make_chunk_uuid(source, chunk_index, ch),
                    vector=vec,
                )
                total_chunks += 1

        print(f"Ingested {total_chunks} chunks from {total_files} file(s).")
    finally:
        wv.close()

if __name__ == "__main__":
    main()
