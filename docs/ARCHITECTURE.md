# Architecture

CMHoC-Polsim is a single Django monolith made of 10 apps sharing one database
(Postgres in production, SQLite for local dev — see the main [README](../README.md)
for setup/deploy). There's no separate API/frontend split: Django views render
templates directly.

## Apps

- **forum** — identity and government structure: provinces, ridings, the real-world
  `PoliticalParty` enum, `UserProfile`, position history (MP/Minister/etc.), party
  affiliation history, cabinets. Despite the name, this is the core hub app, not a
  discussion forum.
- **parties** — the in-game, player-run parties: membership, officer roles,
  leadership elections, votes of no confidence, join requests.
- **elections** — federal elections and by-elections, riding-level results, and the
  polling/seat-projection pipeline (national/regional polls, modifiers, proportional
  list seats).
- **voting** — bills, voting sessions, ballots, per-bill debate posts, and aggregated
  player voting history.
- **scores** — moderator-assigned activity scores (debate/press/legislation/campaign)
  and legacy carry-over ("LT") scores per parliament session.
- **press** — press releases, embedded images, comments.
- **notifications** — in-app notifications and per-user notification preferences.
- **npcs** — persona config for AI-driven NPC characters (one per `UserProfile` or
  per party HQ account).
- **chirps** — a minimal Twitter-style feed, human-posted only.
- **moderator** — moderator permission flags per user, plus an audit log of
  moderator actions.

## Request / data flow

```
Browser → Django views/templates → Django ORM → PostgreSQL (prod) / SQLite (dev)
                                  → media files → Google Cloud Storage (prod) / local disk (dev)
NPC trigger (signal) → Huey task queue → Huey worker → google-genai SDK → Ollama (dev) / Vertex AI Gemini (prod)
```

NPC replies (debate posts, press comments) and AI grading suggestions are never
generated inline in the request/response cycle. A `post_save` signal
([npcs/signals.py](../npcs/signals.py)) enqueues a Huey task on transaction
commit; a separate `run_huey` worker process (`npc_worker` in
docker-compose.yml) picks it up and makes the LLM call. Huey is configured
SQLite-backed (see `HUEY` in settings.py) — no Redis to run, just a db file on
a volume shared between `web` and `npc_worker`. In local dev, `HUEY['immediate']`
defaults to `DEBUG`, so tasks run inline with no worker process needed.

Static files are served by Whitenoise. In production, gunicorn sits behind a
Cloudflare Tunnel with no open inbound ports; see the README's "Deploying" section
for the Docker Compose / GHCR / watchtower flow.

## Caching

The heaviest public, read-only pages in `elections` (election detail, riding
history, the electoral map and its GeoJSON data endpoint, election comparison,
party election history) are wrapped in `@cache_page(60 * 5)`. Cache storage is
`django.core.cache.backends.db.DatabaseCache` — the same Postgres/SQLite
database as everything else, shared across all gunicorn workers (unlike
per-process `LocMemCache`), no Redis to run. The cache table is created by
`python manage.py createcachetable`, which `docker-entrypoint.sh` runs on every
container start (it's a no-op if the table already exists). A 5-minute TTL
means moderator edits to election results can take up to 5 minutes to show on
these public pages; the moderator tools that make those edits live elsewhere
(`moderator` app) and are never cached.

## Two "party" concepts — don't confuse them

- `forum.PoliticalParty` — a fixed enum of real-world Canadian parties
  (Liberal/Conservative/NDP/Bloc/Green/PPC/Independent). Used for election results,
  press releases, cabinets — anything tied to the "real" party a seat belongs to.
- `parties.Party` — the in-game party players actually join, run, and manage
  (membership, leadership elections, platform). Bridged to the real-world enum via
  `parties.Party.political_party`.

For the full table-by-table breakdown and foreign-key map, see
[MODELS.md](MODELS.md).
