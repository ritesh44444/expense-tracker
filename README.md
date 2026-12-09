<div align="center">

# 💰 Expense Tracker

**Full-stack, multi-tenant personal finance & analytics platform built with FastAPI, PostgreSQL, SQLAlchemy, and Docker.**

[![CI](https://github.com/ritesh44444/expense-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/ritesh44444/expense-tracker/actions/workflows/ci.yml)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-46E3B7?style=flat&logo=render&logoColor=white)](https://expense-tracker-86mh.onrender.com)
[![Tests](https://img.shields.io/badge/Tests-42%20passing-brightgreen?style=flat&logo=pytest&logoColor=white)](tests/)
[![Coverage](https://img.shields.io/badge/Coverage-97%25-brightgreen?style=flat)](tests/)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.141-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=flat&logo=docker&logoColor=white)](Dockerfile)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[**Try Live App →**](https://expense-tracker-86mh.onrender.com) · [**Interactive Swagger API Docs →**](https://expense-tracker-86mh.onrender.com/docs) · [**Health Probe →**](https://expense-tracker-86mh.onrender.com/health)

[Architecture](#-system-architecture) · [Data Model](#-database-schema) · [Engineering Decisions](#-engineering-decisions--trade-offs) · [Getting Started](#-getting-started) · [API Reference](#-api-reference) · [Security](SECURITY.md)

</div>

> [!NOTE]
> Hosted on Render's free tier—if the instance has spun down after inactivity, the first request may take ~50 seconds to cold-start.

---

## 🎯 30-Second Live Walkthrough

1. Open [**https://expense-tracker-86mh.onrender.com**](https://expense-tracker-86mh.onrender.com) and click **Try Demo Account (1-Click)**—no signup required.
2. Explore the **Chart.js category breakdown**, **Monthly Budgets** (green *On Track*, amber *Near Limit*, red *Over Budget*), and **Recurring Expenses**.
3. Test server-side search/filters/pagination, download **Export CSV**, or upload [`docs/sample_expenses.csv`](docs/sample_expenses.csv) via **Import CSV**.

---

## ✨ What This Project Does

- **Secure Multi-Tenant Auth & Refresh Rotation:** Argon2 password hashing (`pwdlib`), short-lived HS256 JWTs (`PyJWT`), SHA-256-hashed PostgreSQL refresh tokens with **rotation & reuse detection** (`POST /refresh`, `POST /logout`), sliding-window rate limiting (`429` + `Retry-After`) on auth routes, `IntegrityError` signup race handling, and **1-click Demo Login** (`POST /demo-login`).
- **Server-Side Expense Explorer:** Full CRUD + `PATCH` partial updates (`exclude_unset=True`), plus SQL-backed filtering (`category`, `start_date`, `end_date`), case-insensitive `search`, sorting, and `limit`/`offset` pagination.
- **Real-Time SQL Analytics & Monthly Budgets:** PostgreSQL `SUM`, `COUNT`, and `GROUP BY` aggregations feeding KPI cards, Chart.js category doughnut visualizations, and proportional progress bars—plus `PUT /budgets` upserts joined via `LEFT OUTER JOIN` (`ok`, `warning` ≥ 80%, `over_budget`).
- **Recurring Expenses:** Schedule weekly or monthly bills (`/recurring`) with calendar month-end clamping (`Jan 31` → `Feb 28/29`) and atomic due-date generation (`POST /recurring/process`).
- **Streaming CSV Export & Atomic Bulk Import:** Memory-safe `StreamingResponse` generator export (`.yield_per(200)`) with spreadsheet formula-injection sanitization, paired with transactional bulk CSV import (`2 MB` / `1,000`-row cap, row-level `422` validation errors).
- **Production DevOps:** Same-origin static frontend serving (`/app`), non-root `Dockerfile`, `docker-compose.yml` with healthchecks, Dependabot updates, and GitHub Actions CI running `ruff`, `alembic upgrade head`, `pytest`, and `docker build`.

---

## 🏗️ System Architecture

```mermaid
flowchart TB
    User["Browser UI (/app)"] -->|"HTTP / JSON + Bearer JWT"| Main["FastAPI App (backend/main.py)"]
    Main -->|"StaticFiles (/app)"| User

    subgraph Backend ["FastAPI Layered Backend"]
        Main --> Routers["Routers (health, auth, expenses, budgets, recurring)"]
        Routers -->|"Pydantic v2 Validation"| Schemas["Schemas (schemas.py)"]
        Routers -->|"Depends(get_current_user)"| Security["Security (core/security.py)"]
        Routers -->|"Domain Calls"| Services["Services (auth, expense, budget, recurring)"]
        Config["Settings (core/config.py)"] --> Main
        Config --> Security
        Config --> DB["Session Manager (database.py)"]
    end

    Services --> Models["SQLAlchemy ORM (models.py)"]
    Security --> Models
    Models --> Postgres[("PostgreSQL 16")]
    DB --> Postgres
    Alembic["Alembic Migrations"] -->|"Versioned Schema & Indexes"| Postgres
```

---

## 🗄️ Database Schema

```mermaid
erDiagram
    users ||--o{ expenses : owns
    users ||--o{ budgets : sets
    users ||--o{ recurring_expenses : schedules
    users ||--o{ refresh_tokens : holds

    users {
        int id PK
        string email UK
        string password_hash
    }
    expenses {
        int id PK
        int user_id FK
        string title
        numeric amount
        string category
        date date
        string description
        datetime created_at
    }
    budgets {
        int id PK
        int user_id FK
        string category
        string month
        numeric limit_amount
        datetime created_at
    }
    recurring_expenses {
        int id PK
        int user_id FK
        string title
        numeric amount
        string category
        string frequency
        date next_run_date
        bool is_active
    }
    refresh_tokens {
        int id PK
        int user_id FK
        string token_hash UK
        datetime expires_at
        bool revoked
    }
```

---

## 🧠 Engineering Decisions & Trade-offs

| Decision | Why It Matters |
|---|---|
| **`Decimal` + `Numeric(10, 2)` over `float`** | Prevents binary floating-point rounding drift in financial totals and budget threshold comparisons. |
| **Composite B-Tree Indexes `(user_id, date)` & `(user_id, category)`** | Matches multi-tenant query patterns (`WHERE user_id = ? AND ... ORDER BY date DESC`) under the leftmost-prefix rule. |
| **Row-Scoped Queries Returning `404` (Not `403`)** | Filters every read/write by `id` **and** `current_user.id` at the SQL level so callers cannot enumerate other users' IDs (anti-IDOR). |
| **`LEFT OUTER JOIN` Grouped Subquery for Budgets** | Computes actual vs. budgeted spend in one SQL query while preserving categories with `₹0.00` spent. |
| **`StreamingResponse` + Formula Escaping on CSV** | Streams chunks via `.yield_per(200)` ($O(1)$ server RAM) and prefixes `'=` / `'+'` / `'-'` / `'@'` cells to neutralize CSV formula injection. |
| **Atomic CSV Import (`db.add_all` + rollback on any error)** | Validates all rows before writing so failed uploads never leave partial duplicate records. |
| **Thin Routers + HTTP-Free Services** | Decouples business rules and SQL queries from FastAPI (`HTTPException`), making services reusable and easy to test. |
| **Refresh Token Rotation + Reuse Detection** | Stores only SHA-256 hashes of refresh tokens in PostgreSQL; reusing a rotated token revokes all active sessions for that user. |
| **Thread-Safe Sliding-Window Rate Limiter** | Keyed per client IP (`X-Forwarded-For` aware) + route to protect `/register`, `/login`, `/demo-login`, and `/refresh` with `429` + `Retry-After`. |

---

## 🛠️ Tech Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.12, FastAPI, Pydantic v2, `pydantic-settings`, Uvicorn |
| **Database** | PostgreSQL 16, SQLAlchemy 2.0, `psycopg` 3, Alembic |
| **Auth & Security** | Argon2 (`pwdlib`), PyJWT (`HS256`), SHA-256 refresh-token rotation |
| **Frontend** | HTML5, CSS3, Vanilla JavaScript, Chart.js |
| **Testing & Lint** | `pytest`, `pytest-cov`, FastAPI `TestClient` (`httpx`), `ruff` |
| **Infrastructure** | Docker, Docker Compose, GitHub Actions, Dependabot, Render (`render.yaml`) |

---

## 📁 Project Structure

```text
expense-tracker/
├── .github/
│   ├── ISSUE_TEMPLATE/         # Bug report & feature request templates
│   ├── workflows/ci.yml        # Ruff lint + Alembic + pytest + Docker build check
│   ├── dependabot.yml          # Weekly pip & GitHub Actions update checks
│   └── pull_request_template.md
├── alembic/
│   ├── env.py
│   └── versions/               # Versioned schema, FK, composite index & table migrations
├── backend/
│   ├── core/
│   │   ├── config.py           # Fail-fast BaseSettings & managed Postgres URL normalizer
│   │   ├── rate_limit.py       # Thread-safe sliding-window rate limiter (429 + Retry-After)
│   │   └── security.py         # Argon2 hashing, JWT minting & refresh-token SHA-256 helpers
│   ├── routers/
│   │   ├── auth.py             # /register, /login, /demo-login, /refresh, /logout
│   │   ├── budgets.py          # /budgets CRUD & monthly status
│   │   ├── expenses.py         # /expenses CRUD, summary, CSV export/import
│   │   ├── health.py           # / (browser redirect) and /health (SELECT 1 probe)
│   │   └── recurring.py        # /recurring CRUD & due-expense processor
│   ├── services/
│   │   ├── auth_service.py     # Signup race guard, token rotation & demo seeding
│   │   ├── budget_service.py   # Upsert & LEFT OUTER JOIN spend-vs-budget status
│   │   ├── expense_service.py  # Filtered pagination, SQL summary, CSV streaming/import
│   │   └── recurring_service.py# Weekly/monthly scheduling with month-end clamping
│   ├── database.py
│   ├── main.py                 # App wiring, CORS, OpenAPI metadata, static UI mount (/app)
│   ├── models.py               # User, Expense, Budget, RefreshToken, RecurringExpense
│   └── schemas.py              # Pydantic v2 request/response contracts
├── docs/
│   └── sample_expenses.csv     # Ready-to-import sample transactions
├── frontend/
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── script.js
│   └── style.css
├── tests/                      # 42 automated integration, security & rate-limit tests
├── CONTRIBUTING.md
├── Dockerfile
├── docker-compose.yml
├── LICENSE
├── pyproject.toml
├── render.yaml
├── requirements.txt
├── requirements-dev.txt
└── SECURITY.md
```

---

## 🚀 Getting Started

### Option 1: Docker Compose (Recommended)
Boots PostgreSQL 16, applies Alembic migrations automatically, and starts the full-stack app:

```bash
git clone https://github.com/ritesh44444/expense-tracker.git
cd expense-tracker
docker compose up --build
```

Open **http://127.0.0.1:8000** (redirects to `/app/login.html`) or Swagger docs at **http://127.0.0.1:8000/docs**.

### Option 2: Local Python Environment
Requires Python 3.12+ and PostgreSQL.

```bash
git clone https://github.com/ritesh44444/expense-tracker.git
cd expense-tracker

python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env   # Fill in DATABASE_URL, TEST_DATABASE_URL, SECRET_KEY
createdb expense_tracker
createdb expense_tracker_test

alembic upgrade head
uvicorn backend.main:app --reload
```

Open **http://127.0.0.1:8000/app/login.html** in your browser.

---

## 🔌 API Reference

| Method | Endpoint | Description | Auth |
|---|---|---|---|
| `GET` | `/health` | Readiness probe (`SELECT 1` against Postgres) | Public |
| `POST` | `/register` | Register a new user account (rate-limited) | Public |
| `POST` | `/login` | Authenticate user and issue access + refresh tokens (rate-limited) | Public |
| `POST` | `/demo-login` | One-click login into pre-seeded demo account (rate-limited) | Public |
| `POST` | `/refresh` | Rotate refresh token and issue a fresh token pair (rate-limited) | Public |
| `POST` | `/logout` | Revoke the supplied refresh token | Public |
| `GET` | `/expenses` | Filter, search, sort, and paginate expenses | Bearer JWT |
| `GET` | `/expenses/summary` | SQL-aggregated total, monthly & category breakdown | Bearer JWT |
| `GET` | `/expenses/export` | Stream filtered expenses as `expenses.csv` | Bearer JWT |
| `POST` | `/expenses/import` | Atomic bulk CSV import with row validation | Bearer JWT |
| `GET` | `/expenses/{id}` | Fetch a single expense (owner-scoped) | Bearer JWT |
| `POST` | `/expenses` | Create a new expense | Bearer JWT |
| `PUT` | `/expenses/{id}` | Replace an expense | Bearer JWT |
| `PATCH` | `/expenses/{id}` | Partially update an expense | Bearer JWT |
| `DELETE` | `/expenses/{id}` | Delete an expense | Bearer JWT |
| `PUT` | `/budgets` | Create or update a monthly category budget | Bearer JWT |
| `GET` | `/budgets` | Monthly budgets paired with actual spend & status | Bearer JWT |
| `DELETE` | `/budgets/{id}` | Delete a budget | Bearer JWT |
| `POST` | `/recurring` | Schedule a weekly or monthly recurring expense | Bearer JWT |
| `GET` | `/recurring` | List active recurring expense schedules | Bearer JWT |
| `POST` | `/recurring/process` | Generate due recurring expenses atomically | Bearer JWT |
| `DELETE` | `/recurring/{id}` | Delete a recurring expense schedule | Bearer JWT |

---

## 🧪 Testing & CI

Tests run against a dedicated PostgreSQL test database (`TEST_DATABASE_URL`) via FastAPI `app.dependency_overrides[get_db]`, covering auth flows, refresh token rotation/reuse detection, sliding-window rate limiting (`429`), 1-click demo seeding, cross-user IDOR isolation (`404`), pagination/filtering, SQL aggregations, monthly budgets, recurring expenses, CSV formula sanitization, atomic CSV rollback, and `/health` failure handling.

```bash
ruff check .
pytest --cov=backend --cov-report=term-missing -v
```

**Latest run:** `42 passed`, `97%` backend statement coverage, `0` Ruff lint errors. GitHub Actions runs `ruff check .`, `alembic upgrade head`, `pytest`, and a production `docker build` check on every push and pull request.

See [CONTRIBUTING.md](CONTRIBUTING.md) for local workflow guidelines and [SECURITY.md](SECURITY.md) for security design details.

---

## 👨‍💻 Author

**Ritesh Shaw** · [GitHub](https://github.com/ritesh44444) · [Live Demo](https://expense-tracker-86mh.onrender.com)
