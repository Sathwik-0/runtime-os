# SaaS Example

Demonstrates RuntimeOS building a multi-tenant FastAPI SaaS API.

## What it shows
- T2 PRODUCT mode
- Multi-tenant isolation pattern
- Auth + JWT
- Postgres + Alembic migrations
- Deployment with Docker

## Run it

```bash
cd examples/saas-example
cp .env.example .env
# Fill DATABASE_URL, ANTHROPIC_API_KEY, OPENAI_API_KEY

python dispatch.py
```

This sends a T2 task to RuntimeOS. Within ~2 minutes you get:
- FastAPI app with auth, projects, team members
- Dockerfile + .env.example
- Alembic migrations
- pytest test suite
- Deployment instructions
