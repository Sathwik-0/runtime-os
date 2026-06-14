# Deployment

## Railway (Recommended for getting started)

1. Connect your GitHub repo to Railway
2. Add environment variables from `.env.example`
3. Railway auto-detects Python and deploys `runtime/main.py`
4. Set start command: `python -m runtime.main`

```bash
# Install Railway CLI
npm install -g @railway/cli
railway login
railway init
railway up
```

## Render

1. Create a new Web Service on Render
2. Connect GitHub repo
3. Build command: `pip install -r runtime/requirements.txt`
4. Start command: `python -m runtime.main`
5. Add env vars in Render dashboard

## Docker

```bash
# Build
docker build -f runtime/Dockerfile -t runtime-os .

# Run
docker run --env-file .env runtime-os

# Docker Compose (includes Redis)
docker-compose up -d

# Check health
curl http://localhost:8080/health
```

## Self-Hosting (VPS)

```bash
# On your server
git clone https://github.com/Sathwik-0/runtime-os.git
cd runtime-os
pip install -r runtime/requirements.txt
cp .env.example .env
# Fill .env

# Run with systemd
sudo cp scripts/runtime-os.service /etc/systemd/system/
sudo systemctl enable runtime-os
sudo systemctl start runtime-os
sudo systemctl status runtime-os
```

## Health Check

All deployments expose:
- `GET /health` — liveness (is the process alive?)
- `GET /ready` — readiness (is it ready to process tasks?)

```bash
curl http://your-deployment/health
# → {"status": "ok"}
```

## Deployment Checklist

- [ ] All env vars set (check with `bash scripts/verify.sh`)
- [ ] Supabase schema applied (check with `bash scripts/db-check.sh`)
- [ ] Health endpoint responding
- [ ] First task processed successfully (run `bash scripts/smoke-test.sh`)
- [ ] `llm_generation_tracing` getting rows after first session
- [ ] DLQ monitoring in place (`SELECT COUNT(*) FROM pgmq.q('dlq')`)

## Rollback Strategy

```bash
# Tag releases for easy rollback
git tag v10.0.0
git push origin v10.0.0

# Rollback: redeploy previous tag
git checkout v9.0.0
# Redeploy on your platform
```

Never rollback the Supabase schema without a migration rollback plan. Always test migrations in staging first.
