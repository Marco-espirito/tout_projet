from fastapi import FastAPI

from app.config import settings
from app.database import Base, engine
from app.routers.jobs import router as jobs_router
from app.routers.profile import router as profile_router

Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.app_name, debug=settings.debug)

app.include_router(jobs_router)
app.include_router(profile_router)


@app.get("/")
def root():
    return {"message": "Auto Apply Bot API is running"}