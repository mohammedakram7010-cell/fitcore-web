# FITCORE — Gym Website & Member Management System

Dark, aggressive, modern gym platform built with **Flask**, **SQLAlchemy**, **Alembic**, **Supabase PostgreSQL**, **APScheduler**, **Chart.js**, and **vanilla ES6+ JavaScript**. Runs **locally only** with offline front-desk payment recording (no online payment gateway).

---

## 1. Prerequisites

- **Python 3.11+** (tested on Python 3.14 via `py`)
- A **Supabase** account and project (free tier works great)
- Optional: Gmail account with an **App Password** for SMTP emails (otherwise emails print to the terminal)

---

## 2. Create a Supabase Project & Get Connection Strings

1. Go to [https://supabase.com](https://supabase.com) and create a new project (save your **Database Password**).
2. In the Supabase Dashboard, click **Connect** (top bar) -> **ORMs / Connection string**:
   - **Pooled Connection (`DATABASE_URL`)**: Select **Transaction pooler** (port `6543`, host `aws-0-<region>.pooler.supabase.com`). Used by the Flask app at runtime.
   - **Direct Connection (`DIRECT_URL`)**: Select **Direct connection** (port `5432`, host `db.<project-ref>.supabase.co`). Used by Alembic migrations (`flask db upgrade`).
3. Optional Storage bucket:
   - In **Storage**, create a public bucket named `fitcore-media`.
   - Copy **Project URL** (`SUPABASE_URL`) and **Service Role Key** (`SUPABASE_SERVICE_KEY`) from **Project Settings -> API**.
   - If omitted, uploaded trainer/gallery/transformation images automatically save to `app/static/uploads/`.

---

## 3. Supabase Row Level Security (RLS) & Server Security

- **Secrets stay server-side only:** `DATABASE_URL`, `DIRECT_URL`, and `SUPABASE_SERVICE_KEY` are loaded from `.env` in Python and are **never** rendered in Jinja2 templates or sent to browser JavaScript.
- **How Flask connects:** Your Flask server connects to Supabase PostgreSQL using the privileged `postgres` database role (and uses `SUPABASE_SERVICE_KEY` for optional Storage uploads). That privileged connection bypasses RLS when needed by trusted server code.
- **Enable RLS on all tables** so the public Supabase PostgREST (`anon` / `authenticated`) API cannot read or mutate your tables directly from the internet. After running `flask db upgrade`, you can run this SQL in the Supabase SQL Editor:

```sql
DO $$
DECLARE
  tbl text;
BEGIN
  FOR tbl IN
    SELECT tablename FROM pg_tables WHERE schemaname = 'public'
      AND tablename <> 'alembic_version'
  LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', tbl);
  END LOOP;
END $$;
```

With RLS enabled and no permissive `anon` policies, direct client calls to Supabase REST are denied while Flask continues operating normally via its server-side privileged connection.

---

## 4. Local Setup & Running

```powershell
cd fitcore

# 1. Create and activate virtual environment
py -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables
Copy-Item .env.example .env
# Edit .env and set DATABASE_URL, DIRECT_URL, and SECRET_KEY

# 4. Run database migrations (uses DIRECT_URL)
flask db upgrade

# 5. Seed demo data (safe to re-run)
flask seed

# 6. Start the local server
flask run
```

Open `http://127.0.0.1:5000` in your browser.

`flask seed` prints the demo **Admin**, **Staff**, **Trainer**, and **Member** login credentials in your terminal.

---

## 5. Running Tests

Tests **never** write to your main `public` schema data. Set `TEST_DATABASE_URL` (or reuse your Postgres server with `TEST_DB_SCHEMA=fitcore_test` in `.env`) and run:

```powershell
pytest -v
```
