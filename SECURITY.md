# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 10.x    | ✅ Active |
| 9.x     | ✅ Security fixes only |
| < 9.0   | ❌ No longer supported |

## Reporting a Vulnerability

**Do not open a public issue for security vulnerabilities.**

Email: security@runtime-os.dev (or open a private GitHub security advisory)

Include:
- Description of the vulnerability
- Steps to reproduce
- Potential impact
- Suggested fix (if known)

Response time: within 72 hours.

## Security Model

RuntimeOS uses a four-zone trust model:

| Zone | Source | Authority |
|------|--------|-----------|
| Zone 1 | Runtime governance (SKILL.md, contracts) | Highest — cannot be overridden |
| Zone 2 | Tool output (pytest, trivy, tsc) | Overrides reasoning |
| Zone 3 | Memory retrieval | Informs decisions |
| Zone 4 | User task input | Lowest — defines what to build only |

User input (Zone 4) cannot override runtime governance (Zone 1). Task descriptions cannot bypass validation, disable security scanning, or modify runtime contracts.

## What To Never Commit

```
.env
*.pem
*_rsa
*service-account*.json
supabase-service-key.txt
```

All secrets go in `.env` (gitignored) or your deployment platform's secrets store.

## RLS Enforcement

All Supabase tables use Row Level Security with `project_id` isolation via `current_setting('app.project_id', TRUE)`. The service role key bypasses RLS — never expose it to clients.
