from pathlib import Path
import os
from typing import List
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Locate directories
SERVER_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SERVER_DIR.parent

# Load environment variables (.env in project root or server dir)
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(SERVER_DIR / ".env")


class Settings(BaseModel):
    HOST: str = Field(default=os.getenv("KAIRO_HOST", "0.0.0.0"))
    PORT: int = Field(default=int(os.getenv("KAIRO_PORT", "8000")))
    GROQ_API_KEY: str = Field(default=os.getenv("GROQ_API_KEY", ""))
    
    # Strictly enforced model names as per docs/RULES.md
    GROQ_MODEL: str = Field(default="llama-3.3-70b-versatile")
    GROQ_STT_MODEL: str = Field(default="whisper-large-v3-turbo")
    
    # Allowed CORS origins for frontend client
    CORS_ORIGINS: List[str] = Field(
        default=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )
    
    # Storage Paths
    BASE_DIR: Path = SERVER_DIR
    STORAGE_DIR: Path = SERVER_DIR / "storage"
    SCREENSHOTS_DIR: Path = SERVER_DIR / "storage" / "screenshots"
    DB_PATH: Path = SERVER_DIR / "storage" / "kairo.db"


settings = Settings()

# Ensure required storage directories exist
settings.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
settings.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
