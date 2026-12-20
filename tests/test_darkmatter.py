import pytest

from buddy.darkmatter import DarkMatterEngine, DarkMatterSettings, Evidence


def test_repeated_terms_become_reviewable_candidates():
    engine = DarkMatterEngine(min_sources=2)
    results = engine.analyze([
        Evidence("a", "Warrenvale community hip hop archive", "https://example.org/a", 0.9),
        Evidence("b", "Warrenvale artists preserve local hip hop history", "https://example.org/b", 0.8),
    ])
    by_term = {item.term: item for item in results}
    assert "warrenvale" in by_term
    assert by_term["warrenvale"].status == "candidate_requires_human_review"
    assert by_term["warrenvale"].evidence_ids == ("a", "b")
    assert by_term["warrenvale"].confidence == 0.425


def test_single_source_does_not_create_discovery():
    engine = DarkMatterEngine()
    assert engine.analyze([
        Evidence("a", "A single isolated signal", "https://example.org/a")
    ]) == []


def test_duplicate_evidence_ids_are_rejected():
    engine = DarkMatterEngine()
    evidence = Evidence("same", "repeated source text", "https://example.org/a")
    with pytest.raises(ValueError, match="unique"):
        engine.analyze([evidence, evidence])


@pytest.mark.parametrize(
    "source_uri",
    ["file:///tmp/private.txt", "not-a-url", "ftp://example.org/file"],
)
def test_non_http_sources_are_rejected(source_uri):
    with pytest.raises(ValueError, match="http"):
        Evidence("a", "source text", source_uri)


def test_confidence_must_be_bounded():
    with pytest.raises(ValueError, match="between 0 and 1"):
        Evidence("a", "source text", "https://example.org/a", 1.5)


def test_settings_never_claim_a_live_connection(monkeypatch):
    monkeypatch.setenv("BUDDY_DARKMATTER_ENABLED", "1")
    monkeypatch.setenv("BUDDY_DARKMATTER_PROVIDER", "openai-compatible")
    monkeypatch.setenv("BUDDY_DARKMATTER_BASE_URL", "https://api.example.org/v1")
    monkeypatch.setenv("BUDDY_DARKMATTER_API_KEY", "test-secret")
    status = DarkMatterSettings.from_env().public_status()
    assert status["enabled"] is True
    assert status["provider_configured"] is True
    assert status["live_connection"] is False
    assert status["external_calls_enabled"] is False
