"""Unit tests for IntelliBid frozen Pydantic v2 data contracts."""

import pytest
from pydantic import ValidationError

from core.contracts import BidItem, Chunk, Finding, Page, Requirement


def _sample_page_data() -> dict:
    """Return valid synthetic Page payload."""
    return {
        "bid_id": "bid_A",
        "page_no": 1,
        "text": "Supply and install LED lighting fixtures.",
        "ocr_used": False,
    }


def _sample_chunk_data() -> dict:
    """Return valid synthetic Chunk payload."""
    return {
        "chunk_id": "chunk_001",
        "bid_id": "bid_A",
        "page_no": 1,
        "text": "Supply and install LED lighting fixtures.",
        "kind": "paragraph",
    }


def _sample_bid_item_data() -> dict:
    """Return valid synthetic BidItem payload."""
    return {
        "item_id": "item_001",
        "bid_id": "bid_A",
        "description": "LED lighting fixtures",
        "category": "Lighting and controls",
        "quantity": 20.0,
        "unit": "EA",
        "price": 2500.0,
        "kind": "inclusion",
        "source_text": "Supply and install 20 LED lighting fixtures.",
        "page_no": 1,
        "confidence": 0.95,
    }


def _sample_requirement_data() -> dict:
    """Return valid synthetic Requirement payload."""
    return {
        "req_id": "R01",
        "category": "Lighting and controls",
        "text": "Supply and install LED lighting fixtures.",
    }


def _sample_finding_data() -> dict:
    """Return valid synthetic Finding payload."""
    return {
        "req_id": "R01",
        "bid_id": "bid_A",
        "status": "Included",
        "confidence": 0.95,
        "evidence_item_ids": ["item_001"],
        "evidence_text": "Supply and install 20 LED lighting fixtures.",
        "page_no": 1,
        "reason": "The bid explicitly includes LED lighting fixtures.",
    }


def test_page_valid_construction() -> None:
    """Verify that a valid Page instance can be constructed."""
    page = Page(**_sample_page_data())
    assert page.bid_id == "bid_A"
    assert page.page_no == 1
    assert page.text == "Supply and install LED lighting fixtures."
    assert page.ocr_used is False


def test_page_tables_default_empty_list() -> None:
    """Verify that Page.tables defaults to an empty list."""
    page = Page(**_sample_page_data())
    assert page.tables == []


def test_page_accepts_nested_tables() -> None:
    """Verify that Page.tables accepts a valid nested table structure."""
    tables = [[["Item", "Qty"], ["LED Fixture", "20"]]]
    page = Page(**_sample_page_data(), tables=tables)
    assert page.tables == tables


def test_page_tables_default_independent() -> None:
    """Verify that mutating one Page's tables does not affect another Page."""
    page_one = Page(**_sample_page_data())
    page_two = Page(**_sample_page_data())
    page_one.tables.append([["Row 1", "Value 1"]])
    assert page_two.tables == []


@pytest.mark.parametrize("missing_field", ["bid_id", "page_no", "text", "ocr_used"])
def test_page_missing_required_fields(missing_field: str) -> None:
    """Verify that omitting any required Page field raises ValidationError."""
    payload = _sample_page_data()
    payload.pop(missing_field)
    with pytest.raises(ValidationError):
        Page(**payload)


@pytest.mark.parametrize("kind", ["paragraph", "table_row", "heading"])
def test_chunk_allowed_kinds(kind: str) -> None:
    """Verify that Chunk accepts all three allowed kind literals."""
    payload = _sample_chunk_data()
    payload["kind"] = kind
    chunk = Chunk(**payload)
    assert chunk.kind == kind


def test_chunk_invalid_kind_rejected() -> None:
    """Verify that Chunk rejects unsupported kind values such as 'image'."""
    payload = _sample_chunk_data()
    payload["kind"] = "image"
    with pytest.raises(ValidationError):
        Chunk(**payload)


@pytest.mark.parametrize("missing_field", ["chunk_id", "bid_id", "page_no", "text", "kind"])
def test_chunk_missing_required_fields(missing_field: str) -> None:
    """Verify that omitting any required Chunk field raises ValidationError."""
    payload = _sample_chunk_data()
    payload.pop(missing_field)
    with pytest.raises(ValidationError):
        Chunk(**payload)


def test_bid_item_valid_inclusion() -> None:
    """Verify that a valid inclusion BidItem can be constructed."""
    item = BidItem(**_sample_bid_item_data())
    assert item.item_id == "item_001"
    assert item.kind == "inclusion"
    assert item.confidence == 0.95


@pytest.mark.parametrize(
    "kind",
    ["inclusion", "exclusion", "qualification", "allowance", "alternate"],
)
def test_bid_item_allowed_kinds(kind: str) -> None:
    """Verify that BidItem accepts all five allowed kind literals."""
    payload = _sample_bid_item_data()
    payload["kind"] = kind
    item = BidItem(**payload)
    assert item.kind == kind


def test_bid_item_invalid_kind_rejected() -> None:
    """Verify that BidItem rejects unsupported kind values."""
    payload = _sample_bid_item_data()
    payload["kind"] = "note"
    with pytest.raises(ValidationError):
        BidItem(**payload)


def test_bid_item_nullable_fields_accept_none() -> None:
    """Verify that BidItem nullable fields accept explicit None."""
    payload = _sample_bid_item_data()
    payload.update({"category": None, "quantity": None, "unit": None, "price": None})
    item = BidItem(**payload)
    assert item.category is None
    assert item.quantity is None
    assert item.unit is None
    assert item.price is None


@pytest.mark.parametrize("missing_field", ["category", "quantity", "unit", "price"])
def test_bid_item_missing_required_nullable_field_rejected(missing_field: str) -> None:
    """Verify that omitting a required-but-nullable BidItem field raises ValidationError."""
    payload = _sample_bid_item_data()
    payload.pop(missing_field)
    with pytest.raises(ValidationError):
        BidItem(**payload)


@pytest.mark.parametrize("confidence", [0.0, 1.0])
def test_bid_item_confidence_boundaries_accepted(confidence: float) -> None:
    """Verify that BidItem accepts confidence boundary values 0 and 1."""
    payload = _sample_bid_item_data()
    payload["confidence"] = confidence
    item = BidItem(**payload)
    assert item.confidence == confidence


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_bid_item_confidence_out_of_range_rejected(confidence: float) -> None:
    """Verify that BidItem rejects confidence values below 0 or above 1."""
    payload = _sample_bid_item_data()
    payload["confidence"] = confidence
    with pytest.raises(ValidationError):
        BidItem(**payload)


def test_requirement_valid_construction() -> None:
    """Verify that a valid Requirement instance can be constructed."""
    req = Requirement(**_sample_requirement_data())
    assert req.req_id == "R01"
    assert req.category == "Lighting and controls"
    assert req.text == "Supply and install LED lighting fixtures."


@pytest.mark.parametrize("missing_field", ["req_id", "category", "text"])
def test_requirement_missing_required_fields(missing_field: str) -> None:
    """Verify that omitting req_id, category, or text raises ValidationError."""
    payload = _sample_requirement_data()
    payload.pop(missing_field)
    with pytest.raises(ValidationError):
        Requirement(**payload)


@pytest.mark.parametrize(
    "status",
    ["Included", "Partial", "Excluded", "Not Found", "Unclear"],
)
def test_finding_allowed_statuses(status: str) -> None:
    """Verify that Finding accepts all five exact binding status literals."""
    payload = _sample_finding_data()
    payload["status"] = status
    finding = Finding(**payload)
    assert finding.status == status


@pytest.mark.parametrize(
    "bad_status",
    ["Missing", "included", "partial", "excluded", "not found", "unclear"],
)
def test_finding_invalid_status_rejected(bad_status: str) -> None:
    """Verify that Finding rejects unsupported statuses and wrong capitalization."""
    payload = _sample_finding_data()
    payload["status"] = bad_status
    with pytest.raises(ValidationError):
        Finding(**payload)


@pytest.mark.parametrize("confidence", [0.0, 1.0])
def test_finding_confidence_boundaries_accepted(confidence: float) -> None:
    """Verify that Finding accepts confidence boundary values 0 and 1."""
    payload = _sample_finding_data()
    payload["confidence"] = confidence
    finding = Finding(**payload)
    assert finding.confidence == confidence


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_finding_confidence_out_of_range_rejected(confidence: float) -> None:
    """Verify that Finding rejects confidence values outside [0, 1]."""
    payload = _sample_finding_data()
    payload["confidence"] = confidence
    with pytest.raises(ValidationError):
        Finding(**payload)


def test_finding_nullable_fields_accept_none() -> None:
    """Verify that Finding nullable fields accept explicit None."""
    payload = _sample_finding_data()
    payload.update({"evidence_text": None, "page_no": None})
    finding = Finding(**payload)
    assert finding.evidence_text is None
    assert finding.page_no is None


@pytest.mark.parametrize("missing_field", ["evidence_text", "page_no"])
def test_finding_missing_required_nullable_field_rejected(missing_field: str) -> None:
    """Verify that omitting required-but-nullable Finding fields raises ValidationError."""
    payload = _sample_finding_data()
    payload.pop(missing_field)
    with pytest.raises(ValidationError):
        Finding(**payload)


def test_finding_not_found_without_evidence() -> None:
    """Verify that a Not Found finding supports empty evidence_item_ids and null evidence."""
    finding = Finding(
        req_id="R02",
        bid_id="bid_A",
        status="Not Found",
        confidence=0.9,
        evidence_item_ids=[],
        evidence_text=None,
        page_no=None,
        reason="No relevant statement exists in the bid.",
    )
    assert finding.status == "Not Found"
    assert finding.evidence_item_ids == []
    assert finding.evidence_text is None
    assert finding.page_no is None


def test_finding_rule_flags_default_empty_list() -> None:
    """Verify that Finding.rule_flags defaults to an empty list."""
    finding = Finding(**_sample_finding_data())
    assert finding.rule_flags == []


def test_finding_rule_flags_default_independent() -> None:
    """Verify that mutating one Finding's rule_flags does not affect another Finding."""
    finding_one = Finding(**_sample_finding_data())
    finding_two = Finding(**_sample_finding_data())
    finding_one.rule_flags.append("precedence_applied")
    assert finding_two.rule_flags == []


@pytest.mark.parametrize(
    ("model_cls", "payload"),
    [
        (Page, _sample_page_data()),
        (Chunk, _sample_chunk_data()),
        (BidItem, _sample_bid_item_data()),
        (Requirement, _sample_requirement_data()),
        (Finding, _sample_finding_data()),
    ],
)
def test_model_json_round_trip(model_cls: type, payload: dict) -> None:
    """Verify JSON serialization and deserialization round-trip equality for all models."""
    original = model_cls(**payload)
    serialized = original.model_dump_json()
    reconstructed = model_cls.model_validate_json(serialized)
    assert reconstructed == original
