"""LLM JSON parser tests (no network)."""

from __future__ import annotations

import pytest

from zomato_rec.llm.parser import ParseError, parse_llm_recommendations


def test_parse_valid_json() -> None:
    raw = """
    {
      "summary": "Great Italian picks",
      "recommendations": [
        {"id": "a1", "rank": 1, "explanation": "Best match"},
        {"id": "a2", "rank": 2, "explanation": "Solid second"}
      ]
    }
    """
    parsed = parse_llm_recommendations(raw, allowed_ids=["a1", "a2"], top_k=5)
    assert parsed.summary == "Great Italian picks"
    assert [item.id for item in parsed.recommendations] == ["a1", "a2"]
    assert parsed.recommendations[0].rank == 1
    assert parsed.recommendations[1].rank == 2


def test_parse_strips_markdown_fences() -> None:
    raw = """```json
{"summary": null, "recommendations": [{"id": "a1", "rank": 1, "explanation": "ok"}]}
```"""
    parsed = parse_llm_recommendations(raw, allowed_ids=["a1"], top_k=3)
    assert parsed.recommendations[0].id == "a1"


def test_parse_drops_hallucinated_and_duplicate_ids() -> None:
    raw = """
    {
      "summary": "Nice picks",
      "recommendations": [
        {"id": "a1", "rank": 1, "explanation": "Great"},
        {"id": "hallucinated", "rank": 2, "explanation": "Fake"},
        {"id": "a1", "rank": 3, "explanation": "dup"},
        {"id": "a2", "rank": 4, "explanation": "Also"}
      ]
    }
    """
    parsed = parse_llm_recommendations(raw, allowed_ids=["a1", "a2"], top_k=5)
    assert [item.id for item in parsed.recommendations] == ["a1", "a2"]


def test_parse_truncates_to_top_k() -> None:
    raw = """
    {
      "recommendations": [
        {"id": "a1", "explanation": "one"},
        {"id": "a2", "explanation": "two"},
        {"id": "a3", "explanation": "three"}
      ]
    }
    """
    parsed = parse_llm_recommendations(
        raw, allowed_ids=["a1", "a2", "a3"], top_k=2
    )
    assert len(parsed.recommendations) == 2


def test_parse_bad_json_raises() -> None:
    with pytest.raises(ParseError):
        parse_llm_recommendations("{not-json", allowed_ids=["a1"], top_k=3)


def test_parse_all_hallucinated_raises() -> None:
    raw = '{"recommendations": [{"id": "nope", "explanation": "x"}]}'
    with pytest.raises(ParseError):
        parse_llm_recommendations(raw, allowed_ids=["a1"], top_k=3)


def test_parse_wrong_schema_raises() -> None:
    with pytest.raises(ParseError):
        parse_llm_recommendations('{"hello": "world"}', allowed_ids=["a1"], top_k=3)
