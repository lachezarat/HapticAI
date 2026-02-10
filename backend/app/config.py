from pydantic_settings import BaseSettings
from functools import lru_cache
import os


ENV_PATH = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))


class Settings(BaseSettings):
    google_api_key: str = ""
    upload_dir: str = os.path.join(os.path.dirname(os.path.dirname(__file__)), "tmp", "jobs")
    max_video_size_mb: int = 100
    max_video_duration_sec: int = 180

    # Gemini models
    pro_model: str = "gemini-3-pro-preview"
    flash_model: str = "gemini-3-flash-preview"

    # Video segmentation for 24fps inline upload
    segment_duration_sec: int = 15
    segment_overlap_sec: int = 5
    video_fps: int = 24

    class Config:
        env_file = ENV_PATH
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
