from dataclasses import dataclass
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]

def load_dotenv() -> None:
    """Load a local .env without overriding real process environment variables."""
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key.replace("_", "").isalnum():
            os.environ.setdefault(key, value)

load_dotenv()

@dataclass(frozen=True)
class ModelConfig:
    vocab_size: int = 258
    d_model: int = 256
    n_heads: int = 4
    n_layers: int = 4
    d_ff: int = 768
    max_seq_len: int = 512
    dropout: float = 0.1

def from_env() -> dict:
    return {
        "host": os.getenv("SERIA_HOST", "127.0.0.1"),
        "port": int(os.getenv("SERIA_PORT", "6473")),
        "api_key": os.getenv("SERIA_API_KEY", ""),
        "tls_cert": os.getenv("SERIA_TLS_CERT", ""),
        "tls_key": os.getenv("SERIA_TLS_KEY", ""),
        "model_id": os.getenv("SERIA_MODEL_ID", "seria"),
        "checkpoint": os.getenv("SERIA_CHECKPOINT", "checkpoints/seria.pt"),
        "max_body": int(os.getenv("SERIA_MAX_BODY_BYTES", "65536")),
        "max_context_tokens": int(os.getenv("SERIA_MAX_CONTEXT_TOKENS", "512")),
        "max_output_tokens": int(os.getenv("SERIA_MAX_OUTPUT_TOKENS", "256")),
        "max_skills_loaded": int(os.getenv("SERIA_MAX_SKILLS_LOADED", "4")),
        "allow_memory": os.getenv("SERIA_ALLOW_MEMORY", "0") == "1",
        "memory_db": os.getenv("SERIA_MEMORY_DB", "storage/memory.sqlite"),
        "allow_knowledge": os.getenv("SERIA_ALLOW_KNOWLEDGE", "1") == "1",
        "knowledge_db": os.getenv("SERIA_KNOWLEDGE_DB", "storage/knowledge.sqlite"),
        "web_search_enabled": os.getenv("SERIA_WEB_SEARCH", "1") == "1",
    }
