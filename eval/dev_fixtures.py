"""Development-only synthetic benchmark and evaluation fixtures (never touches data/gold/)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from core.contracts import Status as FrozenScopeStatus
from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import EvaluationCriterion, TenderSummary


@dataclass(slots=True)
class RetrievalEvalCase:
    """Development fixture case for comparing lexical, semantic, and hybrid retrieval."""

    case_id: str
    query: str
    docs: list[ParsedDocument]
    relevant_segment_ids: set[str]


@dataclass(slots=True)
class ScopeEvalCase:
    """Development fixture case for scope-coverage classification and precedence."""

    case_id: str
    criterion: EvaluationCriterion
    docs: list[ParsedDocument]
    expected_status: FrozenScopeStatus


@dataclass(slots=True)
class FinancialGroundCase:
    """Development fixture case for Indian monetary extraction & deterministic grounding."""

    case_id: str
    concept: str
    expected_value: Decimal
    docs: list[ParsedDocument]


def build_retrieval_dev_cases() -> list[RetrievalEvalCase]:
    """Build synthetic construction tender/bid retrieval cases with paraphrases & exclusions."""
    doc1 = ParsedDocument(
        document_id="dev_r1",
        content_hash="dev_h1",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="r1_s1",
                text=(
                    "Defect liability period and workmanship guarantee shall be "
                    "twenty-four months."
                ),
                kind="paragraph",
                source=SourceReference(document_id="dev_r1", filename="bid1.pdf", page_no=1),
            ),
            ParsedSegment(
                segment_id="r1_s2",
                text="Structural RCC concrete mix M30 shall be batched on site.",
                kind="paragraph",
                source=SourceReference(document_id="dev_r1", filename="bid1.pdf", page_no=2),
            ),
            ParsedSegment(
                segment_id="r1_s3",
                text="Temporary road diversion signage and barricades are excluded by others.",
                kind="paragraph",
                source=SourceReference(document_id="dev_r1", filename="bid1.pdf", page_no=3),
            ),
            ParsedSegment(
                segment_id="r1_s4",
                text="Mobilization advance of 10% against bank guarantee.",
                kind="paragraph",
                source=SourceReference(document_id="dev_r1", filename="bid1.pdf", page_no=4),
            ),
            ParsedSegment(
                segment_id="r1_s5",
                text="Contractor proposes 18 months total project duration from work order.",
                kind="paragraph",
                source=SourceReference(document_id="dev_r1", filename="bid1.pdf", page_no=5),
            ),
            ParsedSegment(
                segment_id="r1_s6",
                text="Annual turnover certified for FY 2024-25 is Rs. 12,50,0000.",
                kind="paragraph",
                source=SourceReference(document_id="dev_r1", filename="bid1.pdf", page_no=6),
            ),
        ],
    )
    return [
        RetrievalEvalCase(
            case_id="ret_paraphrase_warranty",
            query="24 month warranty and post-completion maintenance liability",
            docs=[doc1],
            relevant_segment_ids={"r1_s1"},
        ),
        RetrievalEvalCase(
            case_id="ret_exact_grade",
            query="Concrete grade M30 structural mix",
            docs=[doc1],
            relevant_segment_ids={"r1_s2"},
        ),
        RetrievalEvalCase(
            case_id="ret_exclusion_signage",
            query="Supply and installation of highway traffic diversion signage",
            docs=[doc1],
            relevant_segment_ids={"r1_s3"},
        ),
        RetrievalEvalCase(
            case_id="ret_paraphrase_timeline",
            query="Schedule and time to complete construction works",
            docs=[doc1],
            relevant_segment_ids={"r1_s5"},
        ),
    ]


def build_financial_dev_cases() -> list[FinancialGroundCase]:
    """Build Indian-number extraction and grounding cases."""
    return [
        FinancialGroundCase(
            case_id="fin_1cr",
            concept="estimated_budget",
            expected_value=Decimal("10000000"),
            docs=[
                ParsedDocument(
                    document_id="dev_fin1",
                    content_hash="h_fin1",
                    parser_version="1.0",
                    processing_status="completed",
                    text_segments=[
                        ParsedSegment(
                            segment_id="f1_s1",
                            text=(
                                "Tender Ref: PWD/2026/01. Earnest Money Deposit: Rs. 2,00,000. "
                                "Estimated Budget: ₹1,00,00,000 for road widening."
                            ),
                            kind="paragraph",
                            source=SourceReference(
                                document_id="dev_fin1", filename="t1.pdf", page_no=1
                            ),
                        )
                    ],
                )
            ],
        ),
        FinancialGroundCase(
            case_id="fin_2_5cr",
            concept="quoted_total",
            expected_value=Decimal("25000000"),
            docs=[
                ParsedDocument(
                    document_id="dev_fin2",
                    content_hash="h_fin2",
                    parser_version="1.0",
                    processing_status="completed",
                    text_segments=[
                        ParsedSegment(
                            segment_id="f2_s1",
                            text="Total Quoted Bid Amount: Rs. 2.5 crore (inclusive of GST).",
                            kind="paragraph",
                            source=SourceReference(
                                document_id="dev_fin2", filename="b2.pdf", page_no=1
                            ),
                        )
                    ],
                )
            ],
        ),
        FinancialGroundCase(
            case_id="fin_75lac",
            concept="annual_turnover",
            expected_value=Decimal("7500000"),
            docs=[
                ParsedDocument(
                    document_id="dev_fin3",
                    content_hash="h_fin3",
                    parser_version="1.0",
                    processing_status="completed",
                    text_segments=[
                        ParsedSegment(
                            segment_id="f3_s1",
                            text="Certified annual turnover for last FY: 75 lakh.",
                            kind="paragraph",
                            source=SourceReference(
                                document_id="dev_fin3", filename="b3.pdf", page_no=1
                            ),
                        )
                    ],
                )
            ],
        ),
    ]


def build_scope_and_tech_dev_cases() -> list[ScopeEvalCase]:
    """Build development cases covering Included, Partial, Excluded, Unclear, Not Found."""
    doc_mix = ParsedDocument(
        document_id="dev_sc1",
        content_hash="h_sc1",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="sc_s1",
                text="Supply and installation of M30 RCC bridge piers is included in full.",
                kind="paragraph",
                source=SourceReference(
                    document_id="dev_sc1",
                    filename="bid.pdf",
                    page_no=1,
                    source_text=(
                        "Supply and installation of M30 RCC bridge piers is included in full."
                    ),
                ),
            ),
            ParsedSegment(
                segment_id="sc_s2",
                text="Crash barrier supply is included only up to 50% quantity; balance by others.",
                kind="paragraph",
                source=SourceReference(
                    document_id="dev_sc1",
                    filename="bid.pdf",
                    page_no=2,
                    source_text=(
                        "Crash barrier supply is included only up to 50% quantity; "
                        "balance by others."
                    ),
                ),
            ),
            ParsedSegment(
                segment_id="sc_s3",
                text="Temporary traffic diversion signage is excluded by others (N.I.C.).",
                kind="paragraph",
                source=SourceReference(
                    document_id="dev_sc1",
                    filename="bid.pdf",
                    page_no=3,
                    source_text=(
                        "Temporary traffic diversion signage is excluded by others (N.I.C.)."
                    ),
                ),
            ),
            ParsedSegment(
                segment_id="sc_s4",
                text="Drainage works may be included subject to post-award site inspection.",
                kind="paragraph",
                source=SourceReference(
                    document_id="dev_sc1",
                    filename="bid.pdf",
                    page_no=4,
                    source_text=(
                        "Drainage works may be included subject to post-award site inspection."
                    ),
                ),
            ),
        ],
    )
    return [
        ScopeEvalCase(
            case_id="scope_included",
            criterion=EvaluationCriterion(
                criterion_id="sc_1",
                category="scope",
                title="M30 RCC Bridge Piers",
                description="Supply and install M30 RCC bridge piers",
                mandatory=True,
                criterion_type="scope_requirement",
                review_status="approved",
            ),
            docs=[doc_mix],
            expected_status="Included",
        ),
        ScopeEvalCase(
            case_id="scope_partial",
            criterion=EvaluationCriterion(
                criterion_id="sc_2",
                category="scope",
                title="Crash Barrier Supply",
                description="Supply and install full length highway crash barriers",
                mandatory=True,
                criterion_type="scope_requirement",
                review_status="approved",
            ),
            docs=[doc_mix],
            expected_status="Partial",
        ),
        ScopeEvalCase(
            case_id="scope_excluded",
            criterion=EvaluationCriterion(
                criterion_id="sc_3",
                category="scope",
                title="Traffic Diversion Signage",
                description="Provide temporary traffic diversion signage",
                mandatory=True,
                criterion_type="scope_requirement",
                review_status="approved",
            ),
            docs=[doc_mix],
            expected_status="Excluded",
        ),
        ScopeEvalCase(
            case_id="scope_not_found",
            criterion=EvaluationCriterion(
                criterion_id="sc_4",
                category="scope",
                title="Solar Mast Lighting",
                description="Install 12m high solar mast lighting towers",
                mandatory=False,
                criterion_type="scope_requirement",
                review_status="approved",
            ),
            docs=[doc_mix],
            expected_status="Not Found",
        ),
    ]


def build_sample_tender_for_benchmark() -> tuple[TenderSummary, ParsedDocument]:
    """Return a reviewed TenderSummary + source document for local model benchmarking."""
    doc = ParsedDocument(
        document_id="bench_tender",
        content_hash="bench_t_hash",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="bt_1",
                text=(
                    "Tender Ref: NHAI/DEV/2026/09. Authority: National Highways Authority. "
                    "Estimated Budget: ₹1,00,00,000. Completion Duration: 18 months. "
                    "Mandatory: Minimum annual turnover ₹10 crore; Valid ISO 9001 certificate; "
                    "Structural concrete grade M30 required."
                ),
                kind="paragraph",
                source=SourceReference(
                    document_id="bench_tender", filename="tender.pdf", page_no=1
                ),
            )
        ],
    )
    summary = TenderSummary(
        project_title="NHAI Benchmark Culvert",
        tender_reference="NHAI/DEV/2026/09",
        project_category="Bridges",
        estimated_budget=Decimal("10000000"),
        currency="INR",
        completion_duration=18,
        completion_duration_unit="months",
        review_status="approved",
        criteria=[
            EvaluationCriterion(
                criterion_id="b_tech",
                category="technical",
                title="Concrete Grade",
                description="Structural concrete grade M30 required",
                mandatory=True,
                criterion_type="text",
                expected_value="M30",
                comparison_operator="equal",
                review_status="approved",
            ),
            EvaluationCriterion(
                criterion_id="b_scope",
                category="scope",
                title="Traffic Diversion Signage",
                description="Temporary traffic diversion signage",
                mandatory=True,
                criterion_type="scope_requirement",
                review_status="approved",
            ),
        ],
    )
    return summary, doc
