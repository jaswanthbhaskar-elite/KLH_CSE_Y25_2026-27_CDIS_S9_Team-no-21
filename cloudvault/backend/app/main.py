from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.cloudvault.router import router
from app.config import get_settings

settings = get_settings()
app = FastAPI(title=settings.app_title, version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Accept", "Content-Type"],
)
app.include_router(router, prefix="/api/cloudvault")
