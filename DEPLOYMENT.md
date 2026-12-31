# Vercel deployment

The app uses SQLite for local development and PostgreSQL when `DATABASE_URL` is
set. Vercel deployments must use a hosted PostgreSQL database; the function's
local filesystem is not persistent.

## Configure Vercel

1. Create a PostgreSQL database with a provider such as Neon or Supabase. Use
   the provider's pooled connection URL for serverless deployments.
2. In Vercel, set the project root to the repository root and keep the Flask
   framework preset. Vercel detects the Flask `app` in the root `app.py` and
   installs the packages in `requirements.txt`; no custom route rewrite is
   needed.
3. Add these environment variables for each environment you deploy:
   - `DATABASE_URL`: the PostgreSQL connection URL.
   - `FLASK_SECRET_KEY`: a stable, randomly generated secret. Generate one with
     `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
   - `FLASK_COOKIE_SECURE`: set to `1` (Vercel also enables secure cookies).
   - `OPENAI_API_KEY`: optional; required only for AI solution generation.
   - `OPENAI_MODEL`: optional; defaults to `gpt-4o-mini`.
4. Redeploy after saving the environment variables. The database tables are
   created or migrated on the first request.

The hosted database starts empty. The local `tracker.db` is not deployed; copy
any local data separately if you need it in production.
