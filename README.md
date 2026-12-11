# Expense Tracker

**A production-minded full-stack finance API and browser application built to
demonstrate secure multi-user design, database engineering, and clean backend
architecture.**

[![CI](https://github.com/ritesh44444/expense-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/ritesh44444/expense-tracker/actions/workflows/ci.yml)
[![Live demo](https://img.shields.io/badge/Live%20demo-Render-46E3B7?style=flat&logo=render&logoColor=white)](https://expense-tracker-86mh.onrender.com)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> Expense Tracker is a multi-tenant personal finance application with a
> FastAPI backend, PostgreSQL persistence, versioned migrations, a responsive
> vanilla-JavaScript UI, and deployment-ready Docker configuration.

## At a glance

| | |
|---|---|
| **Backend** | FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic |
| **Database** | PostgreSQL 16 with `Numeric(10, 2)` financial values |
| **Security** | Argon2, HS256 JWTs, hashed rotating refresh tokens |
| **Frontend** | HTML5, CSS3, vanilla JavaScript, Chart.js |
| **Quality** | PostgreSQL-backed integration tests, Ruff, GitHub Actions |
| **Deployment** | Docker, Docker Compose, non-root container, Render blueprint |

### What this project demonstrates

- **Secure multi-tenancy:** every expense, budget, and recurring rule is
  queried by both record ID and authenticated user ID.
- **Authentication engineering:** access-token validation, refresh-token
  rotation, reuse detection, logout revocation, and auth-route rate limiting.
- **Database-aware design:** SQL aggregation, composite indexes, transaction
  boundaries, uniqueness constraints, and Alembic migrations.
- **Production concerns:** health checks, CORS configuration, streaming
  responses, CSV limits, formula sanitization, and containerized startup.
- **Clean separation:** thin HTTP routers, reusable service modules, Pydantic
  contracts, and SQLAlchemy ORM models.

## System architecture

```mermaid
flowchart LR
    Browser["Browser UI<br/>HTML / CSS / JavaScript"]
    API["FastAPI application<br/>Routers + dependencies"]
    Service["Service layer<br/>Business rules + SQL"]
    ORM["SQLAlchemy ORM"]
    DB[("PostgreSQL 16")]

    Browser -->|"JSON + Bearer JWT"| API
    API -->|"Validated request"| Service
    Service --> ORM
    ORM --> DB
    API -->|"Same-origin static files"| Browser

    Migrations["Alembic migrations"] --> DB
    CI["GitHub Actions"] -->|"Lint, migrate, test, build"| API
```

The application serves the static frontend from `/app` and exposes the API from
the same FastAPI process. This keeps local and production behavior simple while
still allowing the frontend to call the API from a separate development origin.

## Engineering decisions

| Decision | Reason |
|---|---|
| `Decimal` + `Numeric(10, 2)` | Avoids binary floating-point rounding errors for money. |
| Owner-scoped SQL queries | Prevents cross-user access even if a caller guesses another record ID. |
| SHA-256 refresh-token hashes | Stores no raw refresh token in the database. |
| Refresh reuse detection | Revokes all active sessions for a user if a rotated token is reused. |
| SQL aggregation for summaries | Computes totals and category breakdowns in PostgreSQL rather than in Python. |
| Composite indexes | Supports common `(user_id, date)` and `(user_id, category)` query patterns. |
| Transactional CSV imports | Rolls back the entire upload if validation or database work fails. |
| Streaming CSV export | Uses server-side batching to avoid loading every expense into memory. |
| Router/service separation | Keeps HTTP concerns in routers and reusable business logic in services. |

## Live demo

The deployed application is available at
[expense-tracker-86mh.onrender.com](https://expense-tracker-86mh.onrender.com).
The Render free tier can sleep after inactivity, so the first request may take
longer while the service starts.

Use **Try Demo Account (1-Click)** to explore the dashboard without creating a
new account.

## Quick start with Docker

Docker Compose starts PostgreSQL 16, applies all Alembic migrations, and runs
the API and static frontend.

```bash
git clone https://github.com/ritesh44444/expense-tracker.git
cd expense-tracker
docker compose up --build
```

Open:

- `http://127.0.0.1:8000` — redirects to the login page
- `http://127.0.0.1:8000/app/login.html` — login page
- `http://127.0.0.1:8000/docs` — interactive API documentation
- `http://127.0.0.1:8000/health` — database health check

The Compose stack uses the development credentials shown in
[`docker-compose.yml`](docker-compose.yml). Do not use them in production.

## Local Python setup

Requirements:

- Python 3.12
- PostgreSQL 16 (or a compatible PostgreSQL database)
- A PostgreSQL client such as `psql`/`createdb`, or Docker

Create a virtual environment and install development dependencies:

```bash
git clone https://github.com/ritesh44444/expense-tracker.git
cd expense-tracker
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Create a `.env` file in the repository root:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:5432/expense_tracker
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:5432/expense_tracker_test
SECRET_KEY=replace-with-a-long-random-secret
ALLOWED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000
```

If Docker is available, start only the PostgreSQL service and create the test
database:

```bash
docker compose up -d db
docker compose exec db createdb -U postgres expense_tracker_test
```

Apply migrations and start the server:

```bash
alembic upgrade head
uvicorn backend.main:app --reload
```

The app is then available at `http://127.0.0.1:8000/app/login.html`.

## Configuration

Settings are read from environment variables and an optional `.env` file.
`DATABASE_URL` and `SECRET_KEY` are required.

| Variable | Required | Default | Purpose |
|---|---:|---|---|
| `DATABASE_URL` | Yes | — | SQLAlchemy PostgreSQL URL. `postgres://` and `postgresql://` URLs are normalized to the `psycopg` driver. |
| `SECRET_KEY` | Yes | — | Secret used to sign access tokens. Use a long, random value in production. |
| `TEST_DATABASE_URL` | Tests only | — | Dedicated test database URL. Tests drop and recreate tables in this database. |
| `ALLOWED_ORIGINS` | No | `http://127.0.0.1:5500` | Comma-separated CORS origins, or a JSON array. |
| `ALGORITHM` | No | `HS256` | JWT signing algorithm. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `30` | Access-token lifetime. |
| `REFRESH_TOKEN_EXPIRE_DAYS` | No | `7` | Refresh-token lifetime. |
| `RATE_LIMIT_ENABLED` | No | `true` | Enable auth-route rate limiting. |
| `AUTH_RATE_LIMIT_REQUESTS` | No | `20` | Auth requests allowed within the rate-limit window. |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | No | `60` | Sliding-window duration in seconds. |

The frontend uses same-origin API requests when it is served by FastAPI.
When opened through a Live Server at port 5500 or directly from a file,
`frontend/script.js` sends requests to `http://127.0.0.1:8000`.

## Features

### Authentication and security

- Argon2 password hashing through `pwdlib`
- Short-lived HS256 access tokens and rotating refresh tokens
- Refresh-token hashes stored in PostgreSQL
- Reuse detection that revokes a user's active refresh tokens
- Sliding-window rate limits on registration, login, demo login, and refresh
- Owner-scoped database queries for expenses, budgets, and recurring rules
- User registration race handling and password validation

### Expense management

- Create, replace, partially update, retrieve, and delete expenses
- Filter by category, date range, and case-insensitive text search
- Sort by date, amount, creation time, or title
- Offset pagination with a maximum page size of 100
- SQL totals, expense count, monthly spending, and category breakdown
- Streaming CSV export and transactional CSV import

### Budgets and recurring expenses

- Upsert monthly category budgets
- Compare each budget with actual spending for the selected month
- Return `ok`, `warning`, or `over_budget` status
- Schedule weekly or monthly recurring expenses
- Process due schedules and generate expenses atomically
- Clamp monthly schedules to the final day of shorter months

### Browser interface

- Registration, login, and one-click demo login
- Dashboard summary and category chart
- Expense search, filters, sorting, pagination, edit, and delete
- Monthly budget management
- Recurring-expense management
- CSV import and export

## API overview

All `/expenses`, `/budgets`, and `/recurring` endpoints require
`Authorization: Bearer <access_token>`.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Redirect browser requests to `/app/login.html`; return a JSON welcome message to API clients |
| `GET` | `/health` | Check API and PostgreSQL connectivity |
| `POST` | `/register` | Register a user |
| `POST` | `/login` | Return access and refresh tokens |
| `POST` | `/demo-login` | Return tokens for a seeded demo account |
| `POST` | `/refresh` | Rotate a refresh token and return a new token pair |
| `POST` | `/logout` | Revoke a refresh token |
| `GET` | `/expenses` | List filtered, sorted, and paginated expenses |
| `GET` | `/expenses/summary` | Return SQL-aggregated spending summaries |
| `GET` | `/expenses/export` | Stream filtered expenses as CSV |
| `POST` | `/expenses/import` | Transactionally import a CSV file |
| `GET` | `/expenses/{id}` | Retrieve an owned expense |
| `POST` | `/expenses` | Create an expense |
| `PUT` | `/expenses/{id}` | Replace an expense |
| `PATCH` | `/expenses/{id}` | Partially update an expense |
| `DELETE` | `/expenses/{id}` | Delete an expense |
| `PUT` | `/budgets` | Create or update a monthly category budget |
| `GET` | `/budgets` | Return budgets and spending status for a month |
| `DELETE` | `/budgets/{id}` | Delete an owned budget |
| `POST` | `/recurring` | Create a recurring-expense schedule |
| `GET` | `/recurring` | List active schedules |
| `POST` | `/recurring/process` | Generate due expenses |
| `DELETE` | `/recurring/{id}` | Delete an owned schedule |

For request schemas, validation rules, and response shapes, use the interactive
OpenAPI documentation at `/docs` or the machine-readable schema at `/openapi.json`.

## CSV format

CSV imports expect these columns:

```csv
title,amount,category,date,description
Rent,15000.00,Housing,2026-01-01,Monthly rent
```

- `title`, `amount`, `category`, and `date` are required
- `amount` must be greater than zero and has two-decimal precision
- `date` uses ISO format (`YYYY-MM-DD`)
- The import is limited to 2 MB and 1,000 rows
- Invalid rows return a `422` response with row-level errors
- A failed import is rolled back without partial writes
- Exported cells are sanitized against spreadsheet formula injection

A ready-to-use file is available at
[`docs/sample_expenses.csv`](docs/sample_expenses.csv).

## Testing

Tests use a dedicated PostgreSQL database and create their own schema. They do
not use `DATABASE_URL`; set `TEST_DATABASE_URL` to a disposable test database.

```bash
ruff check .
pytest --cov=backend --cov-report=term-missing -v
```

The test suite covers authentication, refresh rotation and reuse detection,
rate limiting, owner isolation, expense filtering and pagination, summaries,
budgets, recurring schedules, CSV validation and rollback, and health checks.

The CI workflow also verifies Alembic migrations and builds the production
Docker image. See [CONTRIBUTING.md](CONTRIBUTING.md) for development workflow
details.

## Project layout

```text
expense-tracker/
├── backend/
│   ├── core/           # Settings, security, and rate limiting
│   ├── routers/        # FastAPI HTTP endpoints
│   ├── services/       # Business logic and database operations
│   ├── database.py     # SQLAlchemy engine and session
│   ├── main.py         # Application wiring and static frontend mount
│   ├── models.py       # SQLAlchemy models
│   └── schemas.py      # Pydantic request/response schemas
├── frontend/           # HTML, CSS, and JavaScript browser UI
├── alembic/            # Versioned database migrations
├── tests/              # PostgreSQL-backed integration tests
├── docs/               # Sample import data
├── docker-compose.yml  # Local PostgreSQL + application stack
├── Dockerfile          # Production container
├── render.yaml         # Render deployment blueprint
└── requirements*.txt   # Runtime and development dependencies
```

## Deployment

The included [`Dockerfile`](Dockerfile) runs Alembic migrations before starting
Uvicorn as a non-root user. [`render.yaml`](render.yaml) defines a Render web
service and PostgreSQL database; it generates `SECRET_KEY` and supplies the
managed database URL.

For another hosting provider, provide `DATABASE_URL` and `SECRET_KEY`, run
`alembic upgrade head`, and start:

```bash
uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-8000}"
```

Set `ALLOWED_ORIGINS` to the public frontend origin when it is hosted separately.
The included frontend is normally served from the same origin at `/app`.

## Additional documentation

- [CONTRIBUTING.md](CONTRIBUTING.md) — development and pull-request workflow
- [SECURITY.md](SECURITY.md) — security policy and vulnerability reporting
- [LICENSE](LICENSE) — MIT license
