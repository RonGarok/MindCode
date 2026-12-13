"""Seria HTTP API. Run with: python -m seria.server"""
import json
import math
import os
import secrets
import ssl
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import torch
from .config import ModelConfig, from_env
from .model import SeriaTransformer
from .tokenizer import ByteTokenizer, BOS
from .agents import build_prompt
from .memory import MemoryStore

ROOT = Path(__file__).resolve().parents[1]
CFG = from_env()
TOKENIZER = ByteTokenizer()
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
MODEL = None
MODEL_ERROR = None
GENERATION_LOCK = threading.Lock()
MEMORY = None
if CFG['allow_memory']:
    memory_path = Path(CFG['memory_db'])
    if not memory_path.is_absolute():
        memory_path = ROOT / memory_path
    MEMORY = MemoryStore(str(memory_path))

def load_model():
    global MODEL, MODEL_ERROR
    checkpoint = Path(CFG["checkpoint"])
    if not checkpoint.is_absolute():
        checkpoint = ROOT / checkpoint
    if not checkpoint.is_file():
        MODEL_ERROR = "No trained checkpoint found"
        return
    try:
        payload = torch.load(checkpoint, map_location=DEVICE, weights_only=True)
        raw_cfg = payload.get("config", {})
        allowed = {k: raw_cfg[k] for k in ("vocab_size", "d_model", "n_heads", "n_layers", "d_ff", "max_seq_len", "dropout") if k in raw_cfg}
        cfg = ModelConfig(**allowed)
        model = SeriaTransformer(cfg).to(DEVICE)
        model.load_state_dict(payload["model"])
        model.eval()
        MODEL = model
        MODEL_ERROR = None
    except Exception as exc:
        MODEL_ERROR = f"Checkpoint load failed: {type(exc).__name__}"
        MODEL = None

def respond(handler, status, data):
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    handler.wfile.write(raw)

class Handler(BaseHTTPRequestHandler):
    server_version = "SeriaHTTP/1"
    def log_message(self, fmt, *args):
        # Avoid writing prompt bodies or authorization headers to logs.
        super().log_message(fmt, *args)

    def do_GET(self):
        if self.path == "/health":
            respond(self, 200, {"ok": True, "service": "seria", "model": CFG["model_id"], "ready": MODEL is not None})
            return
        if self.path == "/v1/models":
            if not self.authorized():
                return
            respond(self, 200, {"ok": True, "data": [{"id": CFG["model_id"], "object": "model", "ready": MODEL is not None}]})
            return
        respond(self, 404, {"ok": False, "error": "NOT_FOUND", "message": "Unknown route"})

    def authorized(self):
        expected = CFG["api_key"]
        supplied = self.headers.get("Authorization", "")
        if not expected or not secrets.compare_digest(supplied, "Bearer " + expected):
            respond(self, 401, {"ok": False, "error": "UNAUTHORIZED", "message": "Valid bearer token required"})
            return False
        return True

    def do_POST(self):
        if self.path not in ("/v1/chat/completions", "/api/v1/chat"):
            respond(self, 404, {"ok": False, "error": "NOT_FOUND", "message": "Unknown route"})
            return
        if not self.authorized():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > CFG["max_body"]:
            respond(self, 413, {"ok": False, "error": "REQUEST_TOO_LARGE", "message": "Request body missing or too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            respond(self, 400, {"ok": False, "error": "INVALID_JSON", "message": "Body must be UTF-8 JSON"})
            return
        if not isinstance(payload, dict):
            respond(self, 400, {"ok": False, "error": "INVALID_REQUEST", "message": "JSON object expected"})
            return
        model_id = str(payload.get("model", CFG["model_id"]))
        if model_id != CFG["model_id"]:
            respond(self, 404, {"ok": False, "error": "UNKNOWN_MODEL", "message": "Requested model is not hosted here"})
            return
        if MODEL is None:
            respond(self, 503, {"ok": False, "error": "MODEL_NOT_TRAINED", "message": "Seria has no trained checkpoint yet"})
            return
        messages = payload.get("messages")
        if isinstance(messages, list):
            user_parts = [str(m.get("content", "")) for m in messages if isinstance(m, dict) and m.get("role") == "user"]
            user_prompt = "\n".join(user_parts)
        else:
            user_prompt = str(payload.get("message", payload.get("prompt", "")))
        if not user_prompt.strip() or len(user_prompt) > 20000:
            respond(self, 400, {"ok": False, "error": "INVALID_REQUEST", "message": "A prompt between 1 and 20000 characters is required"})
            return
        try:
            memory_requested = payload.get('memory') is True
            user_id = payload.get('user_id')
            memory_context = ''
            if memory_requested and MEMORY is not None and isinstance(user_id, int) and user_id > 0:
                memory_context = MEMORY.recent_context(user_id)
            full_prompt = (('### MEMORY (opt-in)\n' + memory_context + '\n') if memory_context else '') + user_prompt
            prompt, agent = build_prompt(full_prompt, max_skills=CFG['max_skills_loaded'], max_context_chars=12000)
            ids = TOKENIZER.encode(prompt, add_bos=True)
            try:
                requested_tokens = int(payload.get('max_tokens', CFG['max_output_tokens']))
                requested_temperature = float(payload.get('temperature', 0.7))
            except (TypeError, ValueError):
                respond(self, 400, {"ok": False, "error": "INVALID_REQUEST", "message": "max_tokens and temperature must be numeric"})
                return
            max_new = min(max(requested_tokens, 1), CFG['max_output_tokens'])
            if not math.isfinite(requested_temperature):
                respond(self, 400, {"ok": False, "error": "INVALID_REQUEST", "message": "temperature must be finite"})
                return
            temperature = min(max(requested_temperature, 0.05), 1.5)
            context = min(MODEL.cfg.max_seq_len, CFG['max_context_tokens'])
            ids = ids[-context + 1:]
            x = torch.tensor([ids], dtype=torch.long, device=DEVICE)
            with GENERATION_LOCK, torch.inference_mode():
                generated = MODEL.generate(x, max_new_tokens=max_new, temperature=temperature)
            answer_ids = generated[0, len(ids):].tolist()
            answer = TOKENIZER.decode(answer_ids).strip()
            if not answer:
                answer = "Je n'ai pas réussi à produire une réponse exploitable."
            if memory_requested and MEMORY is not None and isinstance(user_id, int) and user_id > 0:
                MEMORY.save(user_id, user_prompt, answer)
            prompt_tokens = len(ids)
            response = {
                "ok": True, "id": "chatcmpl-" + uuid.uuid4().hex,
                "model": CFG["model_id"], "agent": agent, "message": answer,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": answer}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": len(answer_ids), "total_tokens": prompt_tokens + len(answer_ids)}
            }
            respond(self, 200, response)
        except Exception as exc:
            respond(self, 500, {"ok": False, "error": "INTERNAL_ERROR", "message": "Generation failed: " + type(exc).__name__})

def main():
    if not CFG["api_key"]:
        raise SystemExit("SERIA_API_KEY is required; set it in the environment.")
    load_model()
    cert_file, key_file = CFG["tls_cert"], CFG["tls_key"]
    if bool(cert_file) != bool(key_file):
        raise SystemExit("Set both SERIA_TLS_CERT and SERIA_TLS_KEY, or neither.")
    is_loopback = CFG["host"] in ("127.0.0.1", "localhost", "::1")
    if not is_loopback and not cert_file:
        raise SystemExit("Refusing to expose Seria over public plaintext HTTP. Configure TLS or keep SERIA_HOST on loopback behind a private HTTPS proxy.")
    server = ThreadingHTTPServer((CFG["host"], CFG["port"]), Handler)
    if cert_file:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(certfile=cert_file, keyfile=key_file)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
    print("Seria listening on {}:{} ({}); tls={}; trained={}".format(CFG["host"], CFG["port"], DEVICE, bool(cert_file), MODEL is not None))
    server.serve_forever()

if __name__ == "__main__":
    main()
