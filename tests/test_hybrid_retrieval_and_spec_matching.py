"""Tests for hybrid retrieval and specification-aware BOQ matching."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import BOQItem
from core.matching.boq_matcher import extract_critical_specs, match_boq_items
from core.matching.embeddings import FakeEmbedder
from core.matching.retrieval import HybridRetriever
from core.matching.vector_store import ContractorVectorStore


def test_hybrid_retrieval_fuses_exact_lexical_semantic_and_exclusions(tmp_path: Path) -> None:
    """Verify hybrid retrieval captures exact grades, paraphrases, and relevant exclusions."""
    doc = ParsedDocument(
        document_id="doc_bid",
        content_hash="h_bid",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="s1",
                text="Structural RCC concrete grade M30 shall be batched on site.",
                kind="paragraph",
                source=SourceReference(document_id="doc_bid", filename="bid.pdf", page_no=1),
            ),
            ParsedSegment(
                segment_id="s2",
                text="Clause 8.2: Road signage and markings are excluded by others (N.I.C.).",
                kind="paragraph",
                source=SourceReference(document_id="doc_bid", filename="bid.pdf", page_no=2),
            ),
            ParsedSegment(
                segment_id="s3",
                text="Landscaping trees are excluded from contractor scope.",
                kind="paragraph",
                source=SourceReference(document_id="doc_bid", filename="bid.pdf", page_no=3),
            ),
            ParsedSegment(
                segment_id="s4",
                text="Defect liability period is twenty-four months.",
                kind="paragraph",
                source=SourceReference(document_id="doc_bid", filename="bid.pdf", page_no=4),
            ),
        ],
    )

    embedder = FakeEmbedder(dim=32, cache_dir=tmp_path / "emb")
    store = ContractorVectorStore(storage_root=tmp_path / "storage", embedder=embedder)
    retriever = HybridRetriever(vector_store=store)

    hits = retriever.retrieve(
        project_id="proj_1",
        contractor_id="ctr_1",
        docs=[doc],
        query="Supply and install road signage and traffic markings",
        top_k=3,
    )
    hit_ids = [h.segment_id for h in hits]
    assert "s2" in hit_ids
    s2_hit = next(h for h in hits if h.segment_id == "s2")
    assert "excluded" in s2_hit.qualification_indicators
    assert s2_hit.source.page_no == 2


def test_spec_aware_boq_matching_keeps_near_identical_dimensions_distinct() -> None:
    """Verify Rebar 10mm x 150mm does NOT falsely match Rebar 12mm x 180mm."""
    specs_a = extract_critical_specs("Rebar 10 mm diameter, 150 mm depth, Fe500")
    specs_b = extract_critical_specs("Rebar 12 mm diameter, 180 mm depth, Fe500")
    assert specs_a != specs_b

    tender_items = [
        BOQItem(
            boq_item_id="t_rebar_10",
            item_number=None,
            description="Rebar 10 mm diameter, 150 mm depth, Fe500 steel",
            quantity=Decimal("10"),
            unit="MT",
            estimated_rate=Decimal("70000"),
        ),
        BOQItem(
            boq_item_id="t_rebar_12",
            item_number=None,
            description="Rebar 12 mm diameter, 180 mm depth, Fe500 steel",
            quantity=Decimal("15"),
            unit="MT",
            estimated_rate=Decimal("72000"),
        ),
    ]
    contractor_items = [
        BOQItem(
            boq_item_id="c_rebar_12",
            item_number=None,
            description="Rebar 12 mm diameter, 180 mm depth, Fe500 steel",
            quantity=Decimal("15"),
            unit="MT",
            estimated_rate=Decimal("73000"),
            estimated_amount=Decimal("1095000"),
        ),
    ]

    rows = match_boq_items(tender_items, contractor_items, embedder=FakeEmbedder(dim=16))
    by_tid = {r.tender_boq_item_id: r for r in rows}

    # 12mm matches 12mm; 10mm MUST remain unmatched (no false semantic merge!)
    assert by_tid["t_rebar_12"].contractor_boq_item_id == "c_rebar_12"
    assert by_tid["t_rebar_10"].contractor_boq_item_id is None
    assert by_tid["t_rebar_10"].matching_method == "unmatched"


def test_spec_aware_boq_matching_flags_duplicate_item_numbers_and_spec_mismatch() -> None:
    """Verify duplicate tender item numbers and item-number spec conflicts are flagged."""
    tender_items = [
        BOQItem(
            boq_item_id="t1",
            item_number="2.01",
            description="Structural concrete M30 grade",
            quantity=Decimal("100"),
            unit="cum",
            estimated_rate=Decimal("6500"),
        ),
        BOQItem(
            boq_item_id="t2",
            item_number="2.01",
            description="Duplicate entry for concrete",
            quantity=Decimal("50"),
            unit="cum",
            estimated_rate=Decimal("6500"),
        ),
    ]
    contractor_items = [
        BOQItem(
            boq_item_id="c1",
            item_number="2.01",
            description="Structural concrete M25 grade",
            quantity=Decimal("100"),
            unit="cum",
            estimated_rate=Decimal("6000"),
            estimated_amount=Decimal("600000"),
        )
    ]

    rows = match_boq_items(tender_items, contractor_items)
    by_tid = {r.tender_boq_item_id: r for r in rows}
    assert "DUPLICATE_ITEM_NUMBER" in by_tid["t1"].flags
    assert "SPECIFICATION_MISMATCH" in by_tid["t1"].flags
    assert by_tid["t1"].needs_review is True
    # Contractor item c1 is never silently reused for t2
    assert by_tid["t2"].contractor_boq_item_id is None
