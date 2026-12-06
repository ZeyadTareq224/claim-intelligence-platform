"""Build bounded, source-traceable chunks from one completed policy run."""
import base64
import hashlib
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from uuid import UUID

import tiktoken

from app.domain.models import DocumentProcessingRun


@lru_cache(maxsize=1)
def _encoding():
    data = files("app.ai.retrieval").joinpath("cl100k_base.tiktoken").read_bytes()
    if hashlib.sha256(data).hexdigest() != "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7":
        raise ValueError("cl100k_base tokenizer data failed integrity verification")
    ranks = {}
    for line in data.splitlines():
        token, rank = line.split()
        ranks[base64.b64decode(token)] = int(rank)
    return tiktoken.Encoding(
        name="cl100k_base",
        pat_str=r"""'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}++|\p{N}{1,3}+| ?[^\s\p{L}\p{N}]++[\r\n]*+|\s++$|\s*[\r\n]|\s+(?!\S)|\s""",
        mergeable_ranks=ranks,
        special_tokens={"<|endoftext|>": 100257, "<|fim_prefix|>": 100258,
                        "<|fim_middle|>": 100259, "<|fim_suffix|>": 100260,
                        "<|endofprompt|>": 100276},
    )


@dataclass(frozen=True)
class Chunk:
    text: str
    source_block_ids: tuple[UUID, ...]
    source_page_numbers: tuple[int, ...]


def chunker_version(*, target_tokens: int = 450, max_tokens: int = 600) -> str:
    if not 0 < target_tokens <= max_tokens:
        raise ValueError("token budgets must be positive and target must not exceed maximum")
    return f"v1-cl100k_base-target{target_tokens}-max{max_tokens}-overlap0"


def chunk_run(run: DocumentProcessingRun, *, target_tokens: int = 450, max_tokens: int = 600) -> list[Chunk]:
    """Return chunks in page/block order; the caller loads the run's pages and blocks."""
    if run.status != "completed" or run.policy_document_id is None or run.claim_document_id is not None:
        raise ValueError("a completed policy processing run is required")
    chunker_version(target_tokens=target_tokens, max_tokens=max_tokens)
    encoding = _encoding()

    def token_count(text: str) -> int:
        return len(encoding.encode(text, disallowed_special=()))

    chunks: list[Chunk] = []
    parts: list[str] = []
    ids: list[UUID] = []
    pages: list[int] = []

    def flush() -> None:
        if parts:
            chunks.append(Chunk("\n\n".join(parts), tuple(ids), tuple(pages)))
            parts.clear()
            ids.clear()
            pages.clear()

    for page in sorted(run.pages, key=lambda item: item.page_number):
        if page.run_id != run.id:
            raise ValueError("page does not belong to run")
        for block in sorted(page.blocks, key=lambda item: item.block_index):
            if block.page_id != page.id:
                raise ValueError("block does not belong to page")
            remaining = block.normalized_text.strip()
            while remaining:
                if token_count(remaining) > max_tokens:
                    flush()
                    low, high = 1, len(remaining)
                    while low < high:
                        middle = (low + high + 1) // 2
                        if token_count(remaining[:middle]) <= max_tokens:
                            low = middle
                        else:
                            high = middle - 1
                    if token_count(remaining[:low]) > max_tokens:
                        raise ValueError("a character exceeds the token budget")
                    split = remaining.rfind(" ", 0, low + 1)
                    if split > 0 and token_count(remaining[:split]) >= target_tokens:
                        low = split
                    chunks.append(Chunk(remaining[:low], (block.id,), (page.page_number,)))
                    remaining = remaining[low:]
                    continue
                candidate = "\n\n".join([*parts, remaining])
                if parts and (token_count(candidate) > max_tokens or token_count("\n\n".join(parts)) >= target_tokens):
                    flush()
                parts.append(remaining)
                ids.append(block.id)
                pages.append(page.page_number)
                remaining = ""
    flush()
    return chunks
