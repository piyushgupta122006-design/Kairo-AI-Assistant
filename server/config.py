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
    
    # Dual-model configuration: primary tool-calling/reasoning LLM & isolated vision LLM
    GROQ_MODEL: str = Field(default=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"))
    GROQ_VISION_MODEL: str = Field(default=os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b"))
    GROQ_STT_MODEL: str = Field(default=os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo"))
    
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

    # VAD / Barge-In DSP tuning constants
    VAD_RMS_THRESHOLD: float = Field(default=float(os.getenv("VAD_RMS_THRESHOLD", "180.0")))
    VAD_SILENCE_SECONDS: float = Field(default=float(os.getenv("VAD_SILENCE_SECONDS", "1.2")))
    VAD_VOICE_RATIO_THRESHOLD: float = Field(default=float(os.getenv("VAD_VOICE_RATIO_THRESHOLD", "0.52")))
    VAD_MAX_INITIAL_SILENCE_SECONDS: float = Field(default=float(os.getenv("VAD_MAX_INITIAL_SILENCE_SECONDS", "6.0")))
    VAD_MAX_RECORDING_SECONDS: float = Field(default=float(os.getenv("VAD_MAX_RECORDING_SECONDS", "7.0")))
    BARGE_IN_RMS_MIN: float = Field(default=float(os.getenv("BARGE_IN_RMS_MIN", "1250.0")))
    BARGE_IN_RMS_THRESHOLD: float = Field(default=float(os.getenv("BARGE_IN_RMS_THRESHOLD", "1250.0")))
    BARGE_IN_FRAMES_REQUIRED: int = Field(default=int(os.getenv("BARGE_IN_FRAMES_REQUIRED", "5")))
    BARGE_IN_GRACE_MS: int = Field(default=int(os.getenv("BARGE_IN_GRACE_MS", "800")))
    BARGE_IN_VOICE_RATIO_THRESHOLD: float = Field(default=float(os.getenv("BARGE_IN_VOICE_RATIO_THRESHOLD", "0.65")))


settings = Settings()

# Ensure required storage directories exist
settings.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
settings.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
