# Ledgerlane

AI-powered invoice and payment recovery. Agents monitor overdue invoices, score late-payment risk, draft reminders, and wait for your approval before anything is sent.

## Structure

- `apps/api` - FastAPI backend (agents, prompts, services, workers)
- `apps/web` - Next.js frontend
- `scripts` - helper scripts
- `docs` - architecture notes and decisions

## Run the API locally

cd apps/api
python -m venv .venv
..venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env
uvicorn app.main:app --reload


Open http://localhost:8000/docs