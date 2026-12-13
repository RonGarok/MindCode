"""Minimal authenticated HTTP API for Seria v0.2.

Run with SERIA_V02_CHECKPOINT, SERIA_V02_TOKENIZER and SERIA_API_KEY set.
Bind to localhost by default; terminate TLS at a trusted reverse proxy.
"""
from __future__ import annotations
import json, os, secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .inference import SeriaV02Runner
from .research import SeriaResearchAssistant
from ..knowledge import KnowledgeStore, KnowledgeEngine

MAX_BODY=65536

def build_app():
    checkpoint=os.getenv("SERIA_V02_CHECKPOINT","checkpoints/seria-v02.pt")
    tokenizer=os.getenv("SERIA_V02_TOKENIZER","")
    api_key=os.getenv("SERIA_API_KEY","")
    if not api_key: raise RuntimeError("SERIA_API_KEY must be configured")
    if not tokenizer: raise RuntimeError("SERIA_V02_TOKENIZER must be configured")
    runner=SeriaV02Runner.from_checkpoint(checkpoint,tokenizer,device="cpu")
    db=Path(os.getenv("SERIA_KNOWLEDGE_DB","storage/knowledge.sqlite"))
    if not db.is_absolute(): db=Path(__file__).resolve().parents[2]/db
    store=KnowledgeStore(str(db)); engine=KnowledgeEngine(store) if os.getenv("SERIA_WEB_SEARCH","1")=="1" else None
    assistant=SeriaResearchAssistant(runner,store,engine)
    return assistant,api_key

class Handler(BaseHTTPRequestHandler):
    assistant=None; api_key=""
    def _send(self,status,payload):
        raw=json.dumps(payload,ensure_ascii=False).encode("utf-8")
        self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(raw))); self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff"); self.end_headers(); self.wfile.write(raw)
    def _authorized(self):
        return secrets.compare_digest(self.headers.get("Authorization",""),"Bearer "+self.api_key)
    def do_GET(self):
        if self.path=="/health": self._send(200,{"ok":True,"service":"seria-v0.2","ready":self.assistant is not None}); return
        self._send(404,{"ok":False,"error":"NOT_FOUND"})
    def do_POST(self):
        if self.path!="/v1/chat/completions": self._send(404,{"ok":False,"error":"NOT_FOUND"}); return
        if not self._authorized(): self._send(401,{"ok":False,"error":"UNAUTHORIZED"}); return
        try: length=int(self.headers.get("Content-Length","0"))
        except ValueError: length=0
        if length<=0 or length>MAX_BODY: self._send(413,{"ok":False,"error":"REQUEST_TOO_LARGE"}); return
        try: payload=json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError,UnicodeDecodeError): self._send(400,{"ok":False,"error":"INVALID_JSON"}); return
        if not isinstance(payload,dict): self._send(400,{"ok":False,"error":"INVALID_REQUEST"}); return
        messages=payload.get("messages",[])
        question=str(payload.get("message",""))
        if isinstance(messages,list):
            for item in reversed(messages):
                if isinstance(item,dict) and item.get("role")=="user":
                    question=str(item.get("content","")); break
        if not question.strip(): self._send(400,{"ok":False,"error":"EMPTY_MESSAGE"}); return
        try:
            result=self.assistant.ask(question,web_search=payload.get("web_search"),max_new_tokens=min(512,max(1,int(payload.get("max_tokens",192)))))
            self._send(200,{"ok":True,"model":"seria-v0.2","message":result["answer"],"sources":result["sources"],"research":result["research"]})
        except Exception as exc:
            self._send(500,{"ok":False,"error":"INFERENCE_FAILED","detail":type(exc).__name__})
    def log_message(self,fmt,*args): super().log_message(fmt,*args)

def main():
    assistant,key=build_app(); Handler.assistant=assistant; Handler.api_key=key
    host=os.getenv("SERIA_V02_HOST","127.0.0.1"); port=int(os.getenv("SERIA_V02_PORT","6474"))
    server=ThreadingHTTPServer((host,port),Handler); print(f"Seria v0.2 listening on {host}:{port}",flush=True); server.serve_forever()

if __name__=="__main__": main()
