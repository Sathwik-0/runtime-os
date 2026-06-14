"""Dispatch a SaaS API task to RuntimeOS."""
import asyncio
import os
from dotenv import load_dotenv

load_dotenv()


async def main():
    from runtime.db import init_pool, close_pool
    from runtime.queue import send_task

    await init_pool()
    try:
        await send_task(
            project_id="saas-demo",
            task=(
                "Build a REST API for a multi-tenant SaaS app. "
                "Users can create projects and invite team members. "
                "Use FastAPI + PostgreSQL + Alembic. "
                "Include JWT authentication, project CRUD, and member invitations."
            ),
            tier="T2",
            mode="PRODUCT",
            shared_context={
                "environment": "saas",
                "scaling_assumption": "<10k",
                "compliance_scope": "none"
            }
        )
        print("✅ SaaS task dispatched — check worker logs for output")
    finally:
        await close_pool()


asyncio.run(main())
