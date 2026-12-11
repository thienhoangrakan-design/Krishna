import os
import secrets
from pathlib import Path

# Portable relative root: uses KRISHNA_ROOT env if set, otherwise parent of backend/
_DEFAULT_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = Path(os.environ.get("KRISHNA_ROOT", str(_DEFAULT_ROOT))).resolve()

DATA_DIR = PROJECT_ROOT / "data"
VRM_DIR = DATA_DIR / "vrm"
VOICE_DIR = DATA_DIR / "voice"
VOICE_REF_DIR = VOICE_DIR / "ref_clips"
DB_PATH = DATA_DIR / "db" / "krishna_memory.db"

MODELS_DIR = PROJECT_ROOT / "models"
OLLAMA_MODELS_DIR = MODELS_DIR / "ollama"
GGUF_MODELS_DIR = MODELS_DIR / "gguf"
HF_HOME_DIR = MODELS_DIR / "hf"

TOOLS_DIR = PROJECT_ROOT / "tools"
OLLAMA_BIN = TOOLS_DIR / "ollama" / "ollama.exe"
LLAMA_SERVER_BIN = TOOLS_DIR / "llama" / "llama-server.exe"
FFMPEG_DIR = TOOLS_DIR / "ffmpeg"

# Ensure offline caches stay strictly inside PROJECT_ROOT
os.environ.setdefault("HF_HOME", str(HF_HOME_DIR))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(HF_HOME_DIR / "hub"))
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("OLLAMA_MODELS", str(OLLAMA_MODELS_DIR))

# Network & Security: bind strictly to loopback (127.0.0.1)
HOST = "127.0.0.1"
PORT = int(os.environ.get("KRISHNA_PORT", "8765"))
OLLAMA_BASE_URL = os.environ.get("KRISHNA_OLLAMA_URL", "http://127.0.0.1:11434")
LLAMA_BASE_URL = os.environ.get("KRISHNA_LLAMA_URL", "http://127.0.0.1:11435")

# Per-session token (passed by Electron launcher, or generated for local dev)
AUTH_TOKEN = os.environ.get("KRISHNA_AUTH_TOKEN") or secrets.token_urlsafe(32)

DEFAULT_LLM_MODEL = os.environ.get("KRISHNA_LLM_MODEL", "qwen2.5-3b-instruct-q4_k_m.gguf")
DEFAULT_WHISPER_MODEL = os.environ.get("KRISHNA_WHISPER_MODEL", "small")
MAX_VRM_UPLOAD_BYTES = 100 * 1024 * 1024


def find_ffmpeg_exe() -> str | None:
    if FFMPEG_DIR.exists():
        for p in FFMPEG_DIR.rglob("ffmpeg.exe"):
            return str(p)
    return None
