"""Reproducible synthetic retrieval evaluation against an isolated test database."""
import json
import hashlib
import os
import sys
from datetime import date
from decimal import Decimal
from importlib.resources import files
from uuid import uuid4

from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker

from app.ai.retrieval.chunking import chunker_version
from app.ai.retrieval.embeddings import FakeEmbeddingProvider
from app.ai.retrieval.search import search_policy
from app.domain.models import (DocumentChunk, DocumentProcessingRun, ExtractedBlock, ExtractedPage,
                               Organization, Policy, PolicyDocument, PolicyStatus, PolicyType, Vehicle)
from app.repositories.chunks import ChunkRepository


def metrics(ranked, relevant):
    """Return block recall, fixed-denominator precision and reciprocal rank."""
    relevant = set(relevant)
    if not relevant:
        raise ValueError("ranking cases require relevant labels")
    ranked = list(dict.fromkeys(ranked))
    hits3 = len(set(ranked[:3]) & relevant)
    hits5 = len(set(ranked[:5]) & relevant)
    first = next((index for index, label in enumerate(ranked, 1) if label in relevant), None)
    return {"recall_at_3": hits3 / len(relevant), "recall_at_5": hits5 / len(relevant),
            "precision_at_3": hits3 / 3, "mrr": 1 / first if first else 0.0}


def evaluate(sessions):
    dataset = json.loads(files("app.ai.retrieval").joinpath("evaluation_data.json").read_text(encoding="utf-8"))
    org, other_org, vehicle, policy, document, run, sibling, unindexed = [uuid4() for _ in range(8)]
    block_ids = {block["id"]: uuid4() for block in dataset["blocks"]}
    labels = {str(value): key for key, value in block_ids.items()}
    provider = FakeEmbeddingProvider()
    try:
        with sessions.begin() as session:
            session.add_all([Organization(id=org, name="Synthetic evaluation", code=org.hex),
                             Organization(id=other_org, name="Synthetic other", code=other_org.hex)])
            session.flush()
            session.add(Vehicle(id=vehicle, organization_id=org, plate_number="SYN", make="Synthetic", model="Test", manufacture_year=2020))
            session.flush()
            session.add(Policy(id=policy, organization_id=org, vehicle_id=vehicle, policy_number="SYN-100",
                               policy_type=PolicyType.MOTOR_COMPREHENSIVE, status=PolicyStatus.ACTIVE,
                               effective_date=date(2024, 1, 1), expiration_date=date(2025, 1, 1),
                               sum_insured=Decimal("10000"), currency="EGP"))
            session.flush()
            session.add(PolicyDocument(id=document, policy_id=policy, filename="synthetic.pdf", content_type="application/pdf", storage_key="synthetic", document_version=1))
            session.flush()
            for number, ident in enumerate((run, sibling, unindexed), 1):
                session.add(DocumentProcessingRun(id=ident, policy_document_id=document, policy_document_version=number,
                    source_hash=str(number) * 64, extractor_version="evaluation", config_hash="a" * 64,
                    config={}, status="completed", page_count=1))
            session.flush()
            page = uuid4()
            session.add(ExtractedPage(id=page, run_id=run, page_number=1, status="completed", method="native", width=100, height=100, rotation=0))
            session.flush()
            for index, block in enumerate(dataset["blocks"]):
                session.add(ExtractedBlock(id=block_ids[block["id"]], page_id=page, block_index=index,
                    raw_text=block["text"], normalized_text=block["text"], block_type="unknown", method="native", bbox=[0, index, 10, index + 1]))
            sibling_page, sibling_block = uuid4(), uuid4()
            session.add(ExtractedPage(id=sibling_page, run_id=sibling, page_number=1, status="completed", method="native", width=100, height=100, rotation=0))
            session.flush()
            session.add(ExtractedBlock(id=sibling_block, page_id=sibling_page, block_index=0,
                raw_text="An endorsement excludes collision damage.", normalized_text="An endorsement excludes collision damage.",
                block_type="unknown", method="native", bbox=[0, 0, 10, 1]))
        vectors = provider.embed([block["text"] for block in dataset["blocks"]])
        ChunkRepository(sessions).add([DocumentChunk(run_id=run, chunk_index=index, text=block["text"],
            source_block_ids=[block_ids[block["id"]]], source_page_numbers=[1], embedding=vectors[index],
            embedding_provider=provider.provider_name, embedding_model=provider.model_name,
            embedding_dimensions=provider.dimensions, chunker_version=chunker_version(),
            content_hash=hashlib.sha256(block["text"].encode()).hexdigest())
            for index, block in enumerate(dataset["blocks"])])
        sibling_text = "An endorsement excludes collision damage."
        ChunkRepository(sessions).add([DocumentChunk(run_id=sibling, chunk_index=0, text=sibling_text,
            source_block_ids=[sibling_block], source_page_numbers=[1], embedding=provider.embed([sibling_text])[0],
            embedding_provider=provider.provider_name, embedding_model=provider.model_name,
            embedding_dimensions=provider.dimensions, chunker_version=chunker_version(),
            content_hash=hashlib.sha256(sibling_text.encode()).hexdigest())])
        results = {}
        for mode in ("keyword", "vector", "hybrid"):
            scores = []
            for case in dataset["questions"]:
                hits = search_policy(sessions, provider, organization_id=org, policy_number="SYN-100",
                                     run_id=run, query=case["query"], top_k=5, mode=mode)
                ranked = [labels[hit["sources"][0]["block_id"]] for hit in hits]
                scores.append(metrics(ranked, case["relevant"]))
            results[mode] = {name: sum(score[name] for score in scores) / len(scores) for name in scores[0]}
        negatives = {}
        for name, requested_org, number, requested_run in (
            ("cross_organization", other_org, "SYN-100", run),
            ("wrong_policy", org, "OTHER", run),
            ("unindexed_run", org, "SYN-100", unindexed),
        ):
            try:
                search_policy(sessions, provider, organization_id=requested_org, policy_number=number,
                              run_id=requested_run, query="collision")
            except ValueError:
                negatives[name] = True
            else:
                negatives[name] = False
        old_hits = search_policy(sessions, provider, organization_id=org, policy_number="SYN-100",
                                 run_id=run, query="collision", mode="keyword")
        new_hits = search_policy(sessions, provider, organization_id=org, policy_number="SYN-100",
                                 run_id=sibling, query="collision", mode="keyword")
        negatives["version_isolation"] = (bool(old_hits) and bool(new_hits)
            and all(hit["document_version"] == 1 and hit["run_id"] == str(run) for hit in old_hits)
            and all(hit["document_version"] == 2 and hit["run_id"] == str(sibling) for hit in new_hits))
        return {"provider": provider.provider_name, "model": provider.model_name,
                "interpretation": "deterministic correctness baseline; not semantic quality",
                "question_count": len(dataset["questions"]), "metrics": results, "scope_rejections": negatives}
    finally:
        with sessions.begin() as session:
            session.execute(delete(DocumentChunk).where(DocumentChunk.run_id.in_([run, sibling, unindexed])))
            session.execute(delete(DocumentProcessingRun).where(DocumentProcessingRun.id.in_([run, sibling, unindexed])))
            session.execute(delete(PolicyDocument).where(PolicyDocument.id == document))
            session.execute(delete(Policy).where(Policy.id == policy))
            session.execute(delete(Vehicle).where(Vehicle.id == vehicle))
            session.execute(delete(Organization).where(Organization.id.in_([org, other_org])))


def main():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url or url == os.environ.get("DATABASE_URL"):
        print("TEST_DATABASE_URL must point to a separate migrated test database", file=sys.stderr)
        return 1
    engine = create_engine(url)
    try:
        report = evaluate(sessionmaker(engine, expire_on_commit=False))
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if all(report["scope_rejections"].values()) else 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
