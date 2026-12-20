# BuddyForge Publishing & Media — V1 workspace

## Purpose

A publishing-company workspace inside Buddy Computer Forge. It defines an AI-operated editorial, research, creative, production, commerce, customer-care, growth and finance team. The Owner retains final release authority.

## First project

**Northern Cape Sound Archive — Issue 001: Hoodfellaz NC: Die Sound Vannie Ghetto**

The first editorial draft was written from the Hoodfellaz NC / Warrenvale / Waydy-WayDer / Rickeano-Rickeanu material supplied by the Owner in the conversation. The dossier marks the historical and release claims for independent verification. It does not invent interviews, quotations, collaborations, links, or image credits.

## Local run

```bash
python -m pip install -e '.[test]'
export BUDDY_OWNER_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn buddy.ui_app:app --host 127.0.0.1 --port 8741
```

Open `http://127.0.0.1:8741/publishing`. The project dossier API is owner-authenticated at `GET /api/publishing/first-project`.

## Company operating model

1. Planning and commissioning.
2. Research, source tracking and fact-checking.
3. Artist interviews, releases and image permissions.
4. Writing, copy-editing and editorial review.
5. Creative direction, cover and page layout.
6. Web/PDF/print production and quality assurance.
7. Explicit Owner release authorization.
8. Store listing, sales, fulfilment and distribution only after a separate Owner command.

## Commercial principles

The future business workflow covers unit economics, pricing, print and digital costs, subscriptions, sponsorship disclosure, advertising inventory, licensing, royalty accounting, customer data minimization, refund policy, delivery and sales reporting. Payment, storefront and marketing providers are not connected in V1.

## Deliberate release boundary

This build is a private working draft only. It has no publish, store, payment, email, social-posting, customer-outreach, or distribution endpoint. The dashboard labels the release gate as locked. Nothing has been submitted to a public store, sent to an audience, sold, or distributed.

## Media rights

Only genuine photographs supplied by the artists/crew or obtained with documented permission may be used as real-person imagery. Do not substitute generated likenesses. The asset list records missing originals rather than filling them with invented imagery.

## Tests

```bash
python -m pytest -q tests/test_publishing_studio.py
```
