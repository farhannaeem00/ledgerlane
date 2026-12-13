# Ledgerlane

[![CI](https://github.com/farhannaeem00/ledgerlane/actions/workflows/ci.yml/badge.svg)](https://github.com/farhannaeem00/ledgerlane/actions/workflows/ci.yml)

AI agents that chase overdue invoices for you. They find late payments, rate the risk, write polite reminders and wait for your approval before anything is sent.

Small businesses lose time and cash to late payments, and chasing them by hand is awkward and easy to forget. Ledgerlane automates the chasing but keeps a person in charge: **no email leaves the system until someone approves it.**

<!-- Add screenshots here once you have them, for example:
![Overview dashboard](docs/screenshots/overview.png)
![Approvals screen](docs/screenshots/approvals.png)
-->

## What it does

- **Imports invoices** from a CSV file. Customers are created automatically and re-uploading the same file is safe.
- **Finds overdue invoices** and scores each one from 0 to 100 for late-payment risk, using a transparent rule (days late, amount and the customer's payment history).
- **Drafts a reminder** for each one. The tone gets firmer as the invoice ages: friendly, firm, then a final notice.
- **Checks every draft** before a person sees it: the invoice number and amount must match, there must be a recipient, and threatening wording is rejected.
- **Waits for approval.** You can edit a draft, approve and send it, skip it or retry a failed send.
- **Shows what happened.** The dashboard shows what you are owed, what was recovered and how old the debts are. Every step the agents take is recorded in an activity trace.

## How the agents work

```mermaid
flowchart LR
    A[Monitor] --> B[Risk]
    B --> C[Writer]
    C --> D[Reviewer]
    D --> E{You approve?}
    E -- yes --> F[Delivery]
    E -- edit or skip --> C
```

| Agent    | Job                                                                                      |
| -------- | ---------------------------------------------------------------------------------------- |
| Monitor  | Marks open invoices that are past their due date as overdue.                             |
| Risk     | Scores each overdue invoice from 0 to 100 and records why.                               |
| Writer   | Drafts a reminder, using an AI model or fixed templates as a fallback.                   |
| Reviewer | Checks each draft against safety rules before it reaches the approval queue.             |
| Delivery | Sends approved reminders, and skips any whose invoice was paid in the meantime.          |

## Architecture

```mermaid
flowchart LR
    Browser --> Web["Next.js app<br/>(sign-in cookie and API proxy)"]
    Web --> API["FastAPI"]
    API --> DB[("PostgreSQL")]
    API --> LLM["AI model<br/>(any OpenAI-compatible API)"]
    API --> SMTP["Email server"]
```

## Tech stack

- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4
- **Backend:** Python, FastAPI, SQLAlchemy 2, Alembic, Pydantic
- **Database:** PostgreSQL 16
- **AI drafting:** any OpenAI-compatible chat API, such as Groq, Gemini or a local Ollama server
- **Tooling:** Docker Compose, GitHub Actions, pytest, Ruff, ESLint

## Quick start with Docker

You need Docker. The whole stack starts with one command.

```bash
git clone https://github.com/farhannaeem00/ledgerlane.git
cd ledgerlane
cp .env.example .env
```

Open `.env` and set `POSTGRES_PASSWORD` and `SECRET_KEY`. To generate a key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Then start everything:

```bash
docker compose up -d --build
```

Open http://localhost:3000 and create an account. The API documentation is at http://localhost:8000/docs.

By default emails are only logged, never sent, and reminders use fixed templates. See [Configuration](#configuration) to turn on real email or AI drafting.

## Local development

**Backend** (Python 3.12 or newer, and a running PostgreSQL):

```bash
cd apps/api
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env             # then edit DATABASE_URL and SECRET_KEY
alembic upgrade head
uvicorn app.main:app --reload
```

**Frontend** (Node 22 or newer):

```bash
cd apps/web
npm ci
npm run dev
```

The web app talks to the API at `http://127.0.0.1:8000` by default. Set `API_URL` to change it.

**Demo data.** To fill an account with sample customers and invoices, run this from `apps/api` with the backend environment active:

```bash
python ../../scripts/seed_demo.py you@example.com
```

A sample import file is in `scripts/sample_invoices.csv`. It contains one deliberately bad row, so you can see how import errors are reported.

## Tests and checks

```bash
# Backend: lint and tests (the tests need PostgreSQL and use a separate test database)
cd apps/api
ruff check .
pytest

# Frontend: lint and production build
cd apps/web
npm run lint
npm run build
```

All of these run automatically on every push through GitHub Actions.

## Configuration

Settings come from environment variables. See `.env.example` for the full list.

| Variable | Purpose |
| --- | --- |
| `POSTGRES_PASSWORD` | Password for the database container. Required. |
| `SECRET_KEY` | Signs login tokens. Required, and must be a long random value in production. |
| `EMAIL_BACKEND` | `console` only logs emails (default). `smtp` really sends them. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | Mail server settings for `smtp`. STARTTLS on port 587 is supported. |
| `LLM_PROVIDER` | `template` uses fixed email templates (default). `openai_compatible` uses an AI model. |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | The AI provider's endpoint, key and model name. Groq, Gemini and Ollama all work. |
| `COOKIE_SECURE` | Set to `true` when the web app is served over HTTPS. |

## Design decisions

- **A person approves every email.** The agents never send on their own. Delivery re-checks that the invoice is still unpaid right before sending.
- **The AI can never skip the safety rules.** Every draft, AI-written or edited by hand, goes through the Reviewer. If the AI is down or returns something unusable, the system falls back to the fixed templates.
- **Customer data is separated by organization.** Every table is tied to an organization, and every query is scoped to the signed-in user's organization. Tests prove one account cannot see another's data.
- **The browser never sees the login token.** It lives in an httpOnly cookie, and the web app forwards API calls on the server. That also removes the need for CORS configuration.
- **Money is stored as whole cents,** never as floating-point numbers.
- **Repeated actions are safe.** Re-running the agents does not create duplicate drafts, re-importing a file skips existing invoices, and a reminder is locked while it is being sent so it cannot go out twice.
- **Prompt-injection resistant.** Customer-supplied text is passed to the AI as data, not mixed into its instructions, and the Reviewer checks the result.

## Project structure

```
apps/
  api/                  FastAPI backend
    app/
      agents/           monitor, risk, writer, reviewer, delivery and the orchestrator
      prompts/          the instructions given to the AI model
      api/v1/           route handlers
      services/         business logic, CSV import, email sending
      models/           database models
      schemas/          request and response models
      core/             settings and security
    migrations/         Alembic database migrations
    tests/              unit and integration tests
  web/                  Next.js frontend
scripts/                demo data and helper scripts
docker-compose.yml      database, API and web app
```

## Current limitations

This is a working demo, not a finished commercial product. Honest gaps:

- **Payments are not detected automatically.** An invoice is closed with the Mark paid button. Connecting to Stripe or accounting software is the next step.
- **Agents run on demand,** from the Run agents now button, not on a schedule.
- **One currency per dashboard.** Amounts in different currencies are never added together, and there is no currency conversion.
- **No billing, team invitations or password reset yet.**
- **Email uses STARTTLS only** (port 587), not implicit SSL on port 465.