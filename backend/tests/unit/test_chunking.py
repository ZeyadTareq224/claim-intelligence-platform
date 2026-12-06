import os
import subprocess
import sys
from uuid import uuid4

import pytest

from app.ai.retrieval.chunking import _encoding, chunk_run
from app.domain.models import DocumentProcessingRun, ExtractedBlock, ExtractedPage


def make_run(texts):
    run_id = uuid4()
    run = DocumentProcessingRun(id=run_id, policy_document_id=uuid4(), policy_document_version=1, status="completed")
    for number, page_texts in enumerate(texts, 1):
        page_id = uuid4()
        page = ExtractedPage(id=page_id, run_id=run_id, page_number=number)
        for index, text in enumerate(page_texts):
            page.blocks.append(ExtractedBlock(id=uuid4(), page_id=page_id, block_index=index, normalized_text=text))
        run.pages.append(page)
    return run


def test_preserves_order_and_page_references_and_skips_empty_blocks():
    run = make_run([["Coverage applies.", "  "], ["Except for racing.", "Subject to deductible."]])
    run.pages.reverse()
    run.pages[0].blocks.reverse()
    result = chunk_run(run)
    assert len(result) == 1
    assert result[0].text == "Coverage applies.\n\nExcept for racing.\n\nSubject to deductible."
    assert result[0].source_block_ids == (run.pages[1].blocks[0].id, run.pages[0].blocks[1].id, run.pages[0].blocks[0].id)
    assert result[0].source_page_numbers == (1, 2, 2)


def test_splits_oversized_unicode_block_without_losing_text_or_provenance():
    text = "The policy covers 🚗 damage. " * 100
    run = make_run([[text]])
    chunks = chunk_run(run, target_tokens=20, max_tokens=30)
    encoding = _encoding()
    assert len(chunks) > 1
    assert "".join(chunk.text for chunk in chunks) == text.strip()
    assert all(len(encoding.encode(chunk.text, disallowed_special=())) <= 30 for chunk in chunks)
    assert all(chunk.source_block_ids == (run.pages[0].blocks[0].id,) for chunk in chunks)
    assert all(chunk.source_page_numbers == (1,) for chunk in chunks)


def test_related_short_blocks_stay_together_within_budget():
    run = make_run([["Covers accidental damage.", "Excludes racing.", "Subject to a deductible."]])
    chunks = chunk_run(run, target_tokens=20, max_tokens=30)
    assert len(chunks) == 1
    assert chunks[0].text.count("\n\n") == 2


def test_completed_blank_run_returns_no_chunks():
    assert chunk_run(make_run([["", "  "]])) == []


@pytest.mark.parametrize("status,policy_id,claim_id", [("partial", uuid4(), None), ("failed", uuid4(), None), ("completed", None, uuid4())])
def test_rejects_ineligible_run(status, policy_id, claim_id):
    run = make_run([["text"]])
    run.status, run.policy_document_id, run.claim_document_id = status, policy_id, claim_id
    with pytest.raises(ValueError):
        chunk_run(run)


@pytest.mark.parametrize("target,maximum", [(0, 5), (6, 5), (1, 0)])
def test_rejects_invalid_budgets(target, maximum):
    with pytest.raises(ValueError):
        chunk_run(make_run([["text"]]), target_tokens=target, max_tokens=maximum)


def test_rejects_cross_run_page():
    run = make_run([["text"]])
    run.pages[0].run_id = uuid4()
    with pytest.raises(ValueError):
        chunk_run(run)


def test_rejects_cross_page_block():
    run = make_run([["text"]])
    run.pages[0].blocks[0].page_id = uuid4()
    with pytest.raises(ValueError):
        chunk_run(run)


def test_cold_cache_offline_process_chunks_within_budget(tmp_path):
    script = '''
import socket
from types import SimpleNamespace
from uuid import uuid4

def blocked(*args, **kwargs):
    raise AssertionError("network access is forbidden")

socket.socket.connect = blocked
socket.create_connection = blocked
from app.ai.retrieval.chunking import _encoding, chunk_run

run_id, page_id, block_id = uuid4(), uuid4(), uuid4()
text = "Coverage for accidental damage 🚗. " * 50
block = SimpleNamespace(id=block_id, page_id=page_id, block_index=0, normalized_text=text)
page = SimpleNamespace(id=page_id, run_id=run_id, page_number=1, blocks=[block])
run = SimpleNamespace(id=run_id, status="completed", policy_document_id=uuid4(),
                      claim_document_id=None, pages=[page])
chunks = chunk_run(run, target_tokens=20, max_tokens=30)
assert len(chunks) > 1
assert "".join(chunk.text for chunk in chunks) == text.strip()
assert all(len(_encoding().encode(chunk.text, disallowed_special=())) <= 30 for chunk in chunks)
assert all(chunk.source_block_ids == (block_id,) for chunk in chunks)
assert _encoding().encode("hello world") == [15339, 1917]
'''
    env = os.environ.copy()
    env["TIKTOKEN_CACHE_DIR"] = str(tmp_path / "empty-cache")
    result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "empty-cache").exists()


def test_corrupt_tokenizer_data_is_rejected(monkeypatch):
    from app.ai.retrieval import chunking

    class CorruptData:
        def joinpath(self, name):
            return self

        def read_bytes(self):
            return b"corrupt"

    _encoding.cache_clear()
    try:
        monkeypatch.setattr(chunking, "files", lambda package: CorruptData())
        with pytest.raises(ValueError, match="integrity"):
            _encoding()
    finally:
        _encoding.cache_clear()
