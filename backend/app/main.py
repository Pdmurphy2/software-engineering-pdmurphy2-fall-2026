from fastapi import FastAPI

from app.api.health import router as health_router

app = FastAPI(title="Route Weather Planner")

# every endpoint in docs/design.md §7 lives under /api/v1; setting the
# prefix here once means routers added later don't repeat it
app.include_router(health_router, prefix="/api/v1")
