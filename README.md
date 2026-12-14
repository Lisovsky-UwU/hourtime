<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
    <img src="docs/logo.svg" alt="Hourtime" width="96">
  </picture>
</p>

<h1 align="center">Hourtime</h1>

<p align="center">
  A self-hosted time tracker for individuals and teams.
</p>

<p align="center">
  <a href="#screenshots">Screenshots</a> ·
  <a href="#running-it-locally">Run locally</a> ·
  <a href="#deploying">Deploy</a>
</p>

The timer runs on the server, not in a browser tab. Close the tab or switch
browsers — Hourtime keeps counting from the original start time.

## Screenshots

A week at Fieldnote Studio, a fictional team with client projects, internal work,
and billable hours. Select any screenshot to view it at full size.

**Timer** — a running task above an editable log of recent work.

[![Hourtime timer tracking storefront work, with recent entries grouped by day](docs/screenshots/timer.png)](docs/screenshots/timer.png)

| Calendar | Timesheet |
| --- | --- |
| [![Weekly calendar with time blocks coloured by project](docs/screenshots/calendar.png)](docs/screenshots/calendar.png) | [![Weekly timesheet with tasks as rows and daily hours as columns](docs/screenshots/timesheet.png)](docs/screenshots/timesheet.png) |
| See where the week went at a glance. | Enter or adjust daily hours by task. |

**Reports** — see the team's billable hours and amounts by project, shown here in dark mode.

[![Dark-mode summary report with daily billable hours and a breakdown by project](docs/screenshots/reports.png)](docs/screenshots/reports.png)

## What is in the box

- **Accounts** — email and password, Argon2id hashes, opaque session tokens that
  can be revoked on the spot. Registration is behind a switch, because the
  instance is meant to face the open internet.
- **Projects** — a name and a colour, either from the preset palette or picked
  freely. Archive one to keep its history without it cluttering the picker.
- **Tasks** — each project has an active and completed task list. Members can
  create tasks; admins can edit, complete, reopen and delete them. The project
  page compares estimates with completed time from the whole workspace.
- **Timer** — one running entry at a time, with an adjustable start time.
- **Entries** — a flat list where the comment, project, start and end of every
  entry can be edited or deleted. Pick a task when tracking or editing time.
- **Calendar** — see your tracked time in day and week views.
- **Timesheet and reports** — group the personal timesheet by task to log time
  directly against it. Team reports can filter by task, group by task and
  export task data to CSV.
- **Localisation** — English and Russian via `vue-i18n`.

## Stack

| Layer    | Choice                                                        |
| -------- | ------------------------------------------------------------- |
| Backend  | FastAPI, SQLAlchemy 2 (async, psycopg 3), Alembic, Pydantic v2 |
| Storage  | PostgreSQL 18, Redis 8 for the session cache                   |
| Frontend | Vue 3, TypeScript, Pinia, Vue Router, vue-i18n, Vite           |
| Tooling  | uv, ruff, ty, pytest                                           |

## Running it locally

Prerequisites: [uv](https://docs.astral.sh/uv/), Node 20+, Docker.

```bash
cp .env.example .env          # adjust if the defaults clash with something
docker compose up -d          # postgres + redis
```

Backend:

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python -m hourtime          # http://127.0.0.1:8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev                        # http://127.0.0.1:5173
```

The dev server proxies `/api` to the backend, so both run on one origin and CORS
only matters once they are deployed apart.

Open the app, create your account — then set `HOURTIME_ALLOW_REGISTRATION=false`
and restart the API so nobody else can.

> On Windows the API is started through `python -m hourtime` rather than the
> `uvicorn` CLI: uvicorn forces a ProactorEventLoop there, and psycopg's async
> driver cannot run on one.

## Checks

```bash
cd backend
uv run pytest                 # unit tests on fakes + API tests against Postgres
uv run ruff check .
uv run ty check

cd ../frontend
npm run typecheck
npm test                      # pure helpers, Node's own test runner
npm run build
```

The API tests create and migrate a throwaway `hourtime_test` database, so a
running Postgres is required; override its location with
`HOURTIME_TEST_DATABASE_URL`.

## How the backend is laid out

Dependencies point inwards: `domain` ← `interfaces` ← `use_cases` ←
`infrastructure` / `presentation`.

```
backend/src/hourtime/
  domain/          entities and errors — the rules, and nothing else
  interfaces/      the abstractions use cases are written against
  use_cases/       one class per scenario; no SQLAlchemy, no FastAPI, no Redis
  infrastructure/  Postgres, Redis, Argon2, the system clock
  presentation/    HTTP: routers, schemas, error mapping, composition root
```

Two consequences worth knowing:

- **Caching is invisible to the business logic.** `CachedSessionRepository` and
  `CachedUserRepository` wrap the SQL ones behind the plain repository
  interfaces, so an authenticated request resolves its bearer token entirely
  from Redis without a single use case knowing Redis exists. Only these two are
  cached: they are what *every* request reads, whereas projects and entries are
  read once per user action and would buy little for the invalidation they cost.
  A revoked session drops out of the cache immediately — `/auth/logout` takes
  effect on the next request, not when a TTL runs out. Rows edited straight in
  Postgres, on the other hand, stay stale until `HOURTIME_CACHE_TTL_SECONDS`
  elapses. Every cache key is minted by `CacheKey`, so the reader that builds
  one and the writer that drops it cannot drift apart.
- **Latency was measured, not guessed.** On a local Postgres a round trip costs
  ~0.5 ms while the work inside it costs ~0.05 ms, so the cheapest win is fewer
  round trips rather than faster ones. Hence: the entry list pages by asking for
  one row more than it needs instead of running a second `count(*)`, and pooled
  connections are validated only after they have been idle
  (`HOURTIME_DB_PING_AFTER_IDLE_SECONDS`) rather than on every checkout, which
  `pool_pre_ping` would do at 0.57 ms a request.
- **The database enforces the rules too.** A partial unique index on
  `time_entries (user_id) WHERE stopped_at IS NULL` is what actually guarantees
  one running timer per user; the use case only makes the hand-off graceful.
  Allowing parallel timers later is a matter of dropping that index.

## Sessions

Login hands out two opaque random tokens; the database stores only their
SHA-256 digests. Access tokens last 30 minutes, refresh tokens 30 days, and both
halves are replaced on every refresh. Using an already-rotated refresh token is
treated as a leak: every session of that user is revoked. Rows whose refresh
token expired more than `HOURTIME_SESSION_RETENTION_DAYS` ago are swept by a
background task.

The frontend therefore serialises refreshes — two concurrent ones would look
exactly like that leak.

## Configuration

Everything is read from `HOURTIME_*` environment variables; see
[`.env.example`](.env.example) for the full list with defaults. The ones worth
setting deliberately before exposing the instance:

| Variable                        | Why                                            |
| ------------------------------- | ---------------------------------------------- |
| `HOURTIME_ALLOW_REGISTRATION`   | Leave `false` once your account exists         |
| `HOURTIME_CORS_ORIGINS`         | The origin the frontend is actually served from |
| `HOURTIME_PASSWORD_MIN_LENGTH`  | Defaults to 10                                  |
| `HOURTIME_SESSION_RETENTION_DAYS` | How long dead sessions stay auditable         |
| `HOURTIME_CACHE_TTL_SECONDS`    | Staleness bound for edits made outside the app  |
| `HOURTIME_DB_PING_AFTER_IDLE_SECONDS` | Raise it on a flaky link, lower it to 0 to validate every checkout |

## Deploying

Build the frontend (`npm run build`) and serve `frontend/dist` as static files;
run the API behind a reverse proxy that terminates TLS and forwards `/api` to
uvicorn. Tokens travel in the `Authorization` header, so HTTPS is not optional —
without it, every session token is readable on the wire.

`docker-compose.server.yml` does exactly that for a host that already runs
PostgreSQL, Redis and a TLS-terminating proxy: an `api` container (migrates the
database on start) and a `web` container (nginx with the built frontend,
proxying `/api` to the API) listening on `127.0.0.1:${HTTP_PORT}`. On top of the
usual `HOURTIME_*` settings, its `.env` needs:

```bash
COMPOSE_FILE=docker-compose.server.yml
HTTP_PORT=3100                                 # what the outer proxy points at
POSTGRES_NETWORK=docker-containers_pg-network  # external networks the API joins
REDIS_NETWORK=docker-containers_default
HOURTIME_DATABASE_URL=postgresql+psycopg://user:pass@postgres:5432/hourtime
HOURTIME_REDIS_URL=redis://user:pass@redis:6379/3
HOURTIME_CORS_ORIGINS=https://hourtime.example.com
```

Then `git pull && docker compose up -d --build` deploys a new version. The outer
proxy must set `X-Real-IP` and `X-Forwarded-Proto`: the web container passes
them to the API as the client address and scheme.

## License

[Apache License 2.0](LICENSE).

The project is free to use, modify and include in closed products, commercial
ones included. The license carries an explicit patent grant from contributors
and protection against patent litigation. The name "Hourtime" and the logo are
not covered by it — see `NOTICE` and section 6 of the license.
