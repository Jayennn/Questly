# Questly

A location-based quest board for campus. A **Quest Giver** publishes a small paid
task; the payment is held in escrow from publication. An **Adventurer** browses
the Guild within a 2 km radius, applies, is accepted, performs the work and
uploads proof photos. The Quest Giver confirms, escrow releases the funds minus a
10 % commission, and both parties rate each other.

Identity verification with a KTP gates publishing and applying. Trust is built
through XP, level and a Trust Score derived from ratings and completion rate.

## Repository layout

| Path | What it is |
|---|---|
| `backend/` | Django + DRF API — the only component that talks to the database |
| `mobile/` | React Native + Expo app for Quest Givers and Adventurers |
| `admin/` | React + Vite console for Admins |
| `questly-api/` | Bruno collection: every request with assertions |
| `deploy/` | systemd units, cron file, and the production runbook |
| `.railway/` | Railway Infrastructure as Code: the API, its database, and the three scheduled commands as one project |
| `docs/` | Specification, API contract, ERD, implementation notes, and status |

## Start here

| I want to… | Read |
|---|---|
| Understand the product | [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md) |
| Call the API | [`docs/API-CONTRACT.md`](docs/API-CONTRACT.md) |
| Know what is actually built | [`docs/IMPLEMENTATION-STATUS.md`](docs/IMPLEMENTATION-STATUS.md) |
| Browse all documentation | [`docs/README.md`](docs/README.md) |
| Run the project locally | [`deploy/README.md`](deploy/README.md) and [`questly-api/README.md`](questly-api/README.md) |
| Contribute, or act as an AI agent | [`AGENTS.md`](AGENTS.md) |

## Status

The product loop is complete end to end — publish → apply → accept → start →
upload proof → complete → confirm → pay → rate — with escrow, withdrawals, KTP
verification, moderation, sanctions, audit, and the two clients over it. Chat,
notifications, and periodic location updates are deferred; the full breakdown is
in [`docs/IMPLEMENTATION-STATUS.md`](docs/IMPLEMENTATION-STATUS.md) §2.
