"""
Wikipedia Sunburst API

FastAPI backend for dynamic category and article loading.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from .routes import categories, articles

app = FastAPI(
    title="Wikipedia Sunburst API",
    description="Dynamic category exploration with lazy loading",
    version="1.0.0"
)

# CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(categories.router, prefix="/api/categories", tags=["categories"])
app.include_router(articles.router, prefix="/api/categories", tags=["articles"])

# Serve frontend static files
frontend_path = Path(__file__).parent.parent.parent / "frontend"
app.mount("/", StaticFiles(directory=str(frontend_path), html=True), name="frontend")
