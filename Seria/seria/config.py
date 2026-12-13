from dataclasses import dataclass
import os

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
        "model_id": os.getenv("SERIA_MODEL_ID", "seria"),
        "checkpoint": os.getenv("SERIA_CHECKPOINT", "checkpoints/seria.pt"),
        "max_body": int(os.getenv("SERIA_MAX_BODY_BYTES", "65536")),
        "allow_memory": os.getenv("SERIA_ALLOW_MEMORY", "0") == "1",
    }
