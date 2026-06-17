from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import Base, engine
from app.routers import departments, users, tasks, statistics

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="多部门联动处置系统 - 用于交管、住建、财政等部门协同办理斑马线防滑改造等跨部门任务",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_prefix = settings.API_V1_PREFIX
app.include_router(departments.router, prefix=api_prefix)
app.include_router(users.router, prefix=api_prefix)
app.include_router(tasks.router, prefix=api_prefix)
app.include_router(statistics.router, prefix=api_prefix)


@app.get("/", summary="系统健康检查")
def root():
    return {
        "name": settings.PROJECT_NAME,
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "api_prefix": api_prefix
    }
