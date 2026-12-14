"""CPU inference adapter for the single Luth GGUF model.

This module performs inference only. It contains no training or fine-tuning code.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


class LuthRunner:
    def __init__(
        self,
        model_path: str | Path,
        *,
        context_size: int = 4096,
        threads: int = 3,
        batch_size: int = 128,
    ) -> None:
        try:
            from llama_cpp import Llama
        except ImportError as exc:
            raise RuntimeError(
                "llama-cpp-python is missing. Install Seria/requirements.runtime.txt."
            ) from exc

        path = Path(model_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(
                f"Luth GGUF not found: {path}. Run scripts/install_luth_model.sh first."
            )
        if context_size < 512 or context_size > 32768:
            raise ValueError("context_size must be between 512 and 32768")
        if threads < 1 or threads > 16:
            raise ValueError("threads must be between 1 and 16")

        self.model_path = path
        self.context_size = context_size
        self._llm = Llama(
            model_path=str(path),
            n_ctx=context_size,
            n_threads=threads,
            n_batch=max(32, min(batch_size, 512)),
            n_gpu_layers=0,
            use_mmap=True,
            use_mlock=False,
            verbose=False,
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int = 256,
        temperature: float = 0.35,
        top_p: float = 0.9,
    ) -> str:
        if not messages:
            raise ValueError("messages cannot be empty")
        result: dict[str, Any] = self._llm.create_chat_completion(
            messages=messages,
            max_tokens=max(1, min(int(max_tokens), 1024)),
            temperature=max(0.0, min(float(temperature), 1.5)),
            top_p=max(0.05, min(float(top_p), 1.0)),
            repeat_penalty=1.08,
        )
        choices = result.get("choices") or []
        if not choices:
            return ""
        message = choices[0].get("message") or {}
        content = message.get("content", "")
        return content.strip() if isinstance(content, str) else ""
