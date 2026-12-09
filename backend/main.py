from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.core.config import settings
from backend.routers import auth, budgets, expenses, health, recurring

app = FastAPI(
    title="Expense Tracker API",
    version="2.0.0",
    description=(
        "Multi-tenant personal finance API with Argon2 + JWT auth, "
        "refresh-token rotation, SQL analytics, monthly budgets, "
        "recurring schedules, and streaming CSV export/import."
    ),
    contact={
        "name": "Ritesh Shaw",
        "url": "https://github.com/ritesh44444/expense-tracker",
    },
    license_info={"name": "MIT"},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(expenses.router)
app.include_router(budgets.router)
app.include_router(recurring.router)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount(
        "/app",
        StaticFiles(directory=str(FRONTEND_DIR), html=True),
        name="frontend",
    )
