from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./deptlink.db"
    API_V1_PREFIX: str = "/api/v1"
    PROJECT_NAME: str = "多部门联动处置系统"

    class Config:
        env_file = ".env"


settings = Settings()
