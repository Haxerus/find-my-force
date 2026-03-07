import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.auth import init_auth
from app.config import Settings
from app.data.hdf5_loader import HDF5Loader
from app.evaluation import generate_eval_dataset
from app.scoring.engine import ScoringEngine
from app.simulation.engine import SimulationEngine
from app.simulation.scenario import load_scenario
from app.storage.memory import MemoryStore

settings = Settings()
store = MemoryStore(max_observations=settings.observation_buffer_max)

hdf5_loader: Optional[HDF5Loader] = None
sim_engine: Optional[SimulationEngine] = None
scoring_engine: Optional[ScoringEngine] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global hdf5_loader, sim_engine, scoring_engine

    # Startup
    hdf5_loader = HDF5Loader(settings.hdf5_path)
    scenario = load_scenario(settings.scenario_path)
    sim_engine = SimulationEngine(scenario, hdf5_loader, store)
    scoring_engine = ScoringEngine(store)
    init_auth(settings, store)

    # Generate deterministic eval dataset
    eval_obs = generate_eval_dataset(scenario, hdf5_loader)
    store.set_eval_observations(eval_obs)

    yield

    # Shutdown
    if sim_engine:
        await sim_engine.stop()
    if hdf5_loader:
        hdf5_loader.close()


app = FastAPI(
    title="Find My Force - Simulation Server",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["X-API-Key", "Content-Type"],
)


# Request size limit middleware
@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.max_request_size_bytes:
                return Response(
                    status_code=413, content="Request too large"
                )
        except ValueError:
            pass
    # For requests without Content-Length (chunked), read and check body
    if request.method in ("POST", "PUT", "PATCH") and not content_length:
        body = await request.body()
        if len(body) > settings.max_request_size_bytes:
            return Response(
                status_code=413, content="Request too large"
            )
    return await call_next(request)



# Include routers
from app.routers import (  # noqa: E402
    admin,
    config_routes,
    evaluate,
    feed,
    health,
    scores,
    submissions,
)

app.include_router(health.router, tags=["Health"])
app.include_router(config_routes.router, tags=["Config"])
app.include_router(feed.router, tags=["Feed"])
app.include_router(submissions.router, tags=["Submissions"])
app.include_router(scores.router, tags=["Scores"])
app.include_router(evaluate.router, tags=["Evaluate"])
app.include_router(admin.router, tags=["Admin"])

# Serve team reference page at / (lowest priority, after all API routes)
_static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
if os.path.isdir(_static_dir):
    app.mount("/", StaticFiles(directory=_static_dir, html=True), name="static")
