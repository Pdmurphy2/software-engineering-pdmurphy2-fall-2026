"""FastAPI entry point: creates the app, wires CORS, and registers every router."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.geocode import router as geocode_router
from app.api.health import router as health_router
from app.api.trails import router as trails_router
from app.api.trips import router as trips_router

app = FastAPI(title="Route Weather Planner")

# Allow credentialed requests from the local frontend origin.
# Browser behavior and cookie settings: CODE_NOTES.md#browser-authentication-boundaries.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

# Mount the implemented routers under the shared API version prefix.
app.include_router(health_router, prefix="/api/v1")
app.include_router(trips_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(geocode_router, prefix="/api/v1")
app.include_router(trails_router, prefix="/api/v1")
