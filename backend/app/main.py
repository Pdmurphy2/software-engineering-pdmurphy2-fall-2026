"""FastAPI entry point: creates the app, wires CORS, and registers every router."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.geocode import router as geocode_router
from app.api.health import router as health_router
from app.api.trails import router as trails_router
from app.api.trips import router as trips_router

app = FastAPI(title="Route Weather Planner")

# The frontend dev server runs on a different origin (5173 vs 8000) --
# without this, a real browser blocks the request with no server-side
# trace of why (curl/pytest never hit this, since only browsers enforce it).
# allow_credentials is required for auth: the session cookie only travels
# on a cross-origin request if both this and the frontend's fetch calls
# opt in (browsers drop it silently otherwise, no error either side).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

# Every endpoint in docs/design.md §7 lives under /api/v1; setting the
# prefix here once means routers added later don't repeat it.
app.include_router(health_router, prefix="/api/v1")
app.include_router(trips_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(geocode_router, prefix="/api/v1")
app.include_router(trails_router, prefix="/api/v1")
