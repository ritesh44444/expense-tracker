# Contributing to Expense Tracker

Thanks for taking an interest in improving **Expense Tracker**!

## Local Setup

1. Clone the repository and create a Python 3.12 virtual environment:
   ```bash
   git clone https://github.com/ritesh44444/expense-tracker.git
   cd expense-tracker
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements-dev.txt
   ```
2. Copy `.env.example` to `.env` and configure `DATABASE_URL`, `TEST_DATABASE_URL`, and `SECRET_KEY`.
3. Create local databases and apply Alembic migrations:
   ```bash
   createdb expense_tracker
   createdb expense_tracker_test
   alembic upgrade head
   ```

## Development Workflow

- **Run linter:** `ruff check .`
- **Run test suite with coverage:** `pytest --cov=backend --cov-report=term-missing -v`
- **Create a schema migration after editing `backend/models.py`:**
  ```bash
  alembic revision --autogenerate -m "describe_change"
  alembic upgrade head
  ```
- **Keep layers clean:** HTTP parsing and `HTTPException` belong in `backend/routers/`; business rules and SQLAlchemy queries belong in `backend/services/`.

## Pull Requests

- Ensure `ruff check .` passes with zero errors.
- Add integration tests under `tests/` covering new endpoints, edge cases, and cross-user isolation.
- Do not commit `.env`, `.venv/`, or `.coverage` artifacts.
