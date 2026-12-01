"""Frozen Pydantic v2 data contracts for IntelliBid (Section 6).

Binding Scope Coverage Status Definitions (Section 8.3):
- Included: clearly covered, with no limiting qualification.
- Partial: covered in part, reduced quantity or area, a subset of sub-items,
  an allowance instead of a firm price, or conditional on something.
- Excluded: explicitly excluded or assigned to others ("by others", "N.I.C.").
- Not Found: the bid contains no relevant statement.
- Unclear: relevant text exists but is ambiguous or contradictory.

Status Precedence:
    Excluded > Partial > Unclear > Included

Never assign Not Found when relevant text exists.
"""

from typing import Literal

from pydantic import BaseModel, Field

Status = Literal[
    "Included",
    "Partial",
    "Excluded",
    "Not Found",
    "Unclear",
]


class Page(BaseModel):
    """Extracted text and optional table grids for a single bid PDF page."""

    bid_id: str
    page_no: int
    text: str
    ocr_used: bool
    tables: list[list[list[str]]] = Field(default_factory=list)


class Chunk(BaseModel):
    """Logical text unit segmented from a parsed bid page."""

    chunk_id: str
    bid_id: str
    page_no: int
    text: str
    kind: Literal["paragraph", "table_row", "heading"]


class BidItem(BaseModel):
    """Structured scope or pricing line item extracted from a subcontractor bid."""

    item_id: str
    bid_id: str
    description: str
    category: str | None
    quantity: float | None
    unit: str | None
    price: float | None
    kind: Literal[
        "inclusion",
        "exclusion",
        "qualification",
        "allowance",
        "alternate",
    ]
    source_text: str
    page_no: int
    confidence: float = Field(ge=0.0, le=1.0)


class Requirement(BaseModel):
    """Single line item from the master electrical scope checklist."""

    req_id: str
    category: str
    text: str


class Finding(BaseModel):
    """Evidence-backed scope coverage assessment for one requirement and bid."""

    req_id: str
    bid_id: str
    status: Status
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_item_ids: list[str]
    evidence_text: str | None
    page_no: int | None
    reason: str
    rule_flags: list[str] = Field(default_factory=list)
