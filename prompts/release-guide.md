# Release Guide

## Semantic Versioning

RuntimeOS uses `MAJOR.MINOR.PATCH`:

- **MAJOR** — breaking changes to SKILL.md state machine, module contracts, or Supabase schema
- **MINOR** — new modules, new tool adapters, new environment profiles, new analytics views
- **PATCH** — bug fixes, documentation, performance improvements

## Release Process

```bash
# 1. Update version in runtime/__init__.py
echo '__version__ = "11.0.0"' > runtime/__init__.py

# 2. Update SKILL.md frontmatter
sed -i 's/version: 10.0.0/version: 11.0.0/' SKILL.md

# 3. Update CHANGELOG.md — add new section

# 4. Commit
git add -A
git commit -m "chore: release v11.0.0"

# 5. Tag
git tag v11.0.0
git push origin main --tags

# 6. GitHub Release is created automatically by release.yml
```

## Schema Migrations

Never modify existing Supabase tables without a migration file.

For breaking schema changes:
1. Add new migration file to `supabase/`
2. Document migration in CHANGELOG.md
3. Update `supabase/schema.sql` to reflect full current schema
4. Add migration guide in `docs/`

## Backward Compatibility

- SKILL.md tier/mode names are stable — changing them is a MAJOR version
- Module names in `module_registry` are stable
- Supabase table names are stable
- Python public API (`runtime/queue.py`, `runtime/memory.py`) is stable after v1.0
