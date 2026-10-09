# recommendations (M11)

Ranking score and reasons, deliver-today engine, style quiz, reliability and stock freshness jobs (REC-01, GEO-02, SEL-09, SEL-10).

See Implementation Plan §4 (M11) for deliverables, business rules, tests and exit criteria, and ADR-014 for the choices made while building it.

| File | What it holds |
| --- | --- |
| `scoring.py` | SDD §16.2 weighted score (weights from `ranking.weights`), cold start, up to three reasons. Pure. `search.ranking.rank()` delegates here. |
| `deliver_today.py` | SDD §17 promise engine (`compute`, pure) and loaders used by search labels, product detail and the checkout quote. |
| `reliability.py` | Seller reliability score from 30 days of order history. Pure. |
| `popularity.py` | Time-decayed popularity from `interaction_events`, cached in Redis. |
| `service.py` | Feeds, style quiz, seller reliability card, and the jobs (stock reminders, reliability, popularity, missed promises). |
| `router.py` | `GET /recommendations`, `POST /recommendations/occasion`, `POST /me/style-quiz`, `GET /seller/reliability`. |
| `events.py` | Events published by the jobs: `stock.confirm_reminder`, `promise.missed`. |
| `tests/` | Scoring with fixed inputs, 22 deliver-today scenarios, reliability and popularity, API and job tests (db). |

Worker crons (`app/workers/jobs.py`): stock reminders 09:00 EAT daily, reliability 03:10 EAT nightly, popularity hourly, missed promises every 5 minutes.
