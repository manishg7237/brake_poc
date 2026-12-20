"""FastAPI entry point:  uvicorn backend.main:app --reload"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.dependencies import AppState
from .api.routes import core, domain
from .config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = FastAPI(title="Aston Martin V8 Vantage - Brake Maintenance & Troubleshooting API", version="1.0.0",
                  description="Hybrid RAG + deterministic maintenance rule engine over the manufacturer's brake manual. "
                              "Every factual statement carries printed-page and PDF-page citations.")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
    app.state.brake = AppState(settings)
    app.include_router(core.router, prefix="/api")
    app.include_router(domain.router, prefix="/api")

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception) -> JSONResponse:
        logging.getLogger("brake_poc").exception("Unhandled error")
        return JSONResponse(status_code=500, content={"detail": f"Internal error: {type(exc).__name__}"})

    return app


app = create_app()
