# Buddy DarkMatter Core v1

## Purpose

DarkMatter is a provenance-first discovery subsystem for Buddy. It surfaces repeated terms across independent evidence sources so a researcher can investigate candidate relationships that might otherwise be missed.

It is an **assistive discovery tool**, not a truth engine. A repeated term is not proof of a relationship, causation, identity, intent, or wrongdoing. Every output is labelled `candidate_requires_human_review` and retains evidence IDs and source URLs.

## Current implementation

- Local deterministic analysis; no external model or network calls.
- Validates evidence IDs, source URLs and confidence values.
- Requires a candidate to appear in at least two distinct source URLs.
- Produces a transparent confidence heuristic based on source confidence and source coverage.
- Exposes a safe configuration status that never returns secrets.
- Does not persist evidence, execute tools, contact providers, or perform external actions.

## Quick start

```python
from buddy.darkmatter import DarkMatterEngine, Evidence

engine = DarkMatterEngine(min_sources=2)
results = engine.analyze([
    Evidence("source-1", "Warrenvale hip hop community archive", "https://example.org/a"),
    Evidence("source-2", "Warrenvale artists preserve hip hop history", "https://example.org/b"),
])
for item in results:
    print(item.term, item.evidence_ids, item.source_uris, item.confidence)
```

Install the project and run tests:

```bash
python -m pip install -e '.[test]'
python -m pytest -q
```

## Configuration

Copy `docs/darkmatter.env.example` into your deployment's secret/configuration manager and set values there. Do not commit real API keys.

- `BUDDY_DARKMATTER_ENABLED=0` keeps the subsystem disabled by default.
- `BUDDY_DARKMATTER_PROVIDER=local` selects local deterministic discovery.
- `BUDDY_DARKMATTER_BASE_URL` is reserved for a future reviewed provider adapter.
- `BUDDY_DARKMATTER_API_KEY` is detected as configured but is never returned by status output.

**Important:** provider configuration is not a live connection. This release deliberately sets `live_connection=false` and `external_calls_enabled=false`. No provider API adapter is enabled in v1. A later integration requires a selected provider, secret provisioning, endpoint allowlisting, timeout/retry policy, data-handling review, and explicit owner approval.

## Security and governance

- Do not place personal, confidential, or regulated data into test/example evidence.
- Treat all candidate findings as untrusted until independently verified.
- Keep source provenance with each finding.
- Do not connect this module to computer execution or an autonomous action path.
- External provider calls and operational actions remain disabled.
- The Owner approval gateway remains the authority for any future action integration.

## Release gate

This module is part of `main` and is verified by GitHub Actions on every change. External provider calls, live-service integrations, and production deployment still require explicit Owner approval and a separate reviewed change; nothing in this module enables them by itself.
