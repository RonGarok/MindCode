"""Internet research and shared, source-backed knowledge for Seria.

The module deliberately uses only the Python standard library. It stores extracted
documentation, not model weights. Network content is treated as untrusted input.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import sqlite3
import time
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urljoin, urlparse
from urllib.request import (
    HTTPRedirectHandler, Request, build_opener,
)

USER_AGENT = "SeriaKnowledgeBot/0.2 (+documentation research; contact: admin)"
MAX_PAGE_BYTES = 1_000_000
MAX_TEXT_CHARS = 18_000
TRUSTED_HOSTS = (
    "docs.python.org", "docs.rs", "developer.mozilla.org", "debian.org",
    "freedesktop.org", "kernel.org", "learn.microsoft.com",
    "developer.apple.com", "w3.org", "ietf.org", "sqlite.org",
    "docs.docker.com", "docs.github.com", "go.dev", "rust-lang.org",
    "nodejs.org", "php.net", "postgresql.org", "service-public.fr",
    "legifrance.gouv.fr", "data.gouv.fr", "cnil.fr",
)


class UnsafeURL(ValueError):
    pass


def _validate_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise UnsafeURL("Only HTTP(S) URLs are allowed")
    if parsed.username or parsed.password:
        raise UnsafeURL("Credentials in URLs are not allowed")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise UnsafeURL("Local addresses are not allowed")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)}
    except OSError as exc:
        raise UnsafeURL("Host could not be resolved") from exc
    if not addresses:
        raise UnsafeURL("Host has no address")
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%")[0])
        if not ip.is_global:
            raise UnsafeURL("Private or reserved network destinations are blocked")
    return url


class SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        _validate_url(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.title_parts = []
        self.in_title = False
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "title":
            self.in_title = True
        if tag in ("script", "style", "noscript", "svg", "nav", "footer", "header"):
            self.skip_depth += 1
        if tag in ("p", "br", "div", "li", "h1", "h2", "h3", "pre", "code", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        if tag in ("script", "style", "noscript", "svg", "nav", "footer", "header") and self.skip_depth:
            self.skip_depth -= 1
        if tag in ("p", "div", "li", "h1", "h2", "h3", "pre", "tr"):
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)
        if not self.skip_depth:
            clean = " ".join(data.split())
            if clean:
                self.parts.append(clean + " ")

    def result(self):
        title = " ".join(" ".join(self.title_parts).split())[:300]
        text = re.sub(r"[ \t]+", " ", "".join(self.parts))
        text = re.sub(r"\n\s*\n+", "\n", text).strip()
        return title, text[:MAX_TEXT_CHARS]


def _extract(raw: bytes, content_type: str) -> tuple[str, str]:
    decoded = raw.decode("utf-8", errors="replace")
    if "html" in content_type.lower() or re.search(r"<(?:html|!doctype|body|title)\b", decoded[:1000], re.I):
        parser = TextExtractor()
        parser.feed(decoded)
        return parser.result()
    return "", re.sub(r"\s+", " ", decoded).strip()[:MAX_TEXT_CHARS]


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def source_score(url: str) -> float:
    host = _host(url)
    if host.endswith(".gov") or host.endswith(".gouv.fr") or host.endswith(".edu"):
        return 0.96
    if any(host == item or host.endswith("." + item) for item in TRUSTED_HOSTS):
        return 0.90
    if host.endswith(".org"):
        return 0.66
    return 0.48


def _chunks(text: str, size: int = 850):
    paragraphs = [p.strip() for p in re.split(r"\n+|(?<=[.!?])\s{2,}", text) if len(p.strip()) >= 60]
    current = ""
    for paragraph in paragraphs:
        while len(paragraph) > size:
            if current:
                yield current
                current = ""
            yield paragraph[:size]
            paragraph = paragraph[size:]
        if current and len(current) + len(paragraph) + 1 > size:
            yield current
            current = paragraph
        else:
            current = (current + "\n" + paragraph).strip()
    if current:
        yield current


class KnowledgeStore:
    """Shared general knowledge. No user_id is accepted by this store."""

    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS documents (
                    url TEXT PRIMARY KEY, title TEXT NOT NULL, domain TEXT NOT NULL,
                    confidence REAL NOT NULL, content TEXT NOT NULL,
                    fetched_at INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'active'
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS knowledge_chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL, title TEXT NOT NULL, content TEXT NOT NULL,
                    FOREIGN KEY(url) REFERENCES documents(url) ON DELETE CASCADE
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_url ON knowledge_chunks(url)")
            db.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts
                USING fts5(title, content, url UNINDEXED, tokenize='unicode61')
            """)

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def add_document(self, url: str, title: str, content: str, confidence: float) -> bool:
        content = content[:MAX_TEXT_CHARS].strip()
        if len(content) < 120:
            return False
        pieces = list(_chunks(content))
        if not pieces:
            return False
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO documents(url,title,domain,confidence,content,fetched_at,status) "
                "VALUES(?,?,?,?,?,?, 'active') ON CONFLICT(url) DO UPDATE SET "
                "title=excluded.title,domain=excluded.domain,confidence=excluded.confidence,"
                "content=excluded.content,fetched_at=excluded.fetched_at,status='active'",
                (url, title or _host(url), _host(url), float(confidence), content, int(time.time()))
            )
            db.execute("DELETE FROM knowledge_chunks WHERE url=?", (url,))
            db.execute("DELETE FROM knowledge_fts WHERE url=?", (url,))
            for piece in pieces:
                db.execute("INSERT INTO knowledge_chunks(url,title,content) VALUES(?,?,?)",
                           (url, title or _host(url), piece))
                db.execute("INSERT INTO knowledge_fts(title,content,url) VALUES(?,?,?)",
                           (title or _host(url), piece, url))
        return True

    def add_document_if_absent(self, url: str, title: str, content: str, confidence: float) -> bool:
        """Insert a document only when its stable URI is absent; never overwrite."""
        content = content[:MAX_TEXT_CHARS].strip()
        if len(content) < 120:
            return False
        pieces = list(_chunks(content))
        if not pieces:
            return False
        with closing(self._connect()) as db, db:
            cursor = db.execute(
                "INSERT OR IGNORE INTO documents(url,title,domain,confidence,content,fetched_at,status) "
                "VALUES(?,?,?,?,?,?, 'active')",
                (url, title or "Seria internal note", "internal", float(confidence), content, int(time.time()))
            )
            if cursor.rowcount != 1:
                return False
            for piece in pieces:
                db.execute("INSERT INTO knowledge_chunks(url,title,content) VALUES(?,?,?)",
                           (url, title or "Seria internal note", piece))
                db.execute("INSERT INTO knowledge_fts(title,content,url) VALUES(?,?,?)",
                           (title or "Seria internal note", piece, url))
        return True

    def search(self, query: str, limit: int = 3) -> list[dict]:
        terms = list(dict.fromkeys(re.findall(r"[\w]{3,}", query.lower(), flags=re.UNICODE)))[:8]
        if not terms:
            return []
        expression = " OR ".join('"' + term.replace('"', '') + '"' for term in terms)
        try:
            with closing(self._connect()) as db:
                rows = db.execute(
                    "SELECT f.title, f.content, f.url, d.confidence "
                    "FROM knowledge_fts f JOIN documents d ON d.url=f.url "
                    "WHERE knowledge_fts MATCH ? AND d.status='active' "
                    "ORDER BY bm25(knowledge_fts), d.confidence DESC LIMIT ?",
                    (expression, max(1, min(limit, 5)))
                ).fetchall()
        except sqlite3.OperationalError:
            return []
        return [{"title": r[0], "content": r[1], "url": r[2], "confidence": r[3]} for r in rows]

    def count(self) -> int:
        with closing(self._connect()) as db:
            return int(db.execute("SELECT COUNT(*) FROM documents WHERE status='active'").fetchone()[0])

    def sources(self, limit: int = 5) -> list[dict]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT title,url,confidence,fetched_at FROM documents WHERE status='active' "
                "ORDER BY fetched_at DESC LIMIT ?", (max(1, min(limit, 20)),)
            ).fetchall()
        return [{"title": r[0], "url": r[1], "confidence": r[2], "fetched_at": r[3]} for r in rows]


class WebResearcher:
    """DuckDuckGo HTML search + bounded, SSRF-resistant page retrieval."""

    def __init__(self, timeout: int = 5):
        self.timeout = max(3, min(int(timeout), 12))
        self.opener = build_opener(SafeRedirectHandler())

    def _request(self, url: str, accept: str):
        _validate_url(url)
        request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
        with self.opener.open(request, timeout=self.timeout) as response:
            final_url = _validate_url(response.geturl())
            raw = response.read(MAX_PAGE_BYTES + 1)
            if len(raw) > MAX_PAGE_BYTES:
                raise ValueError("Page exceeds size limit")
            return final_url, raw, response.headers.get("Content-Type", "")

    def search(self, query: str, limit: int = 4) -> list[dict]:
        from urllib.parse import urlencode
        url = "https://html.duckduckgo.com/html/?" + urlencode({"q": query[:300]})
        try:
            _, raw, content_type = self._request(url, "text/html")
            parser = _SearchParser()
            parser.feed(raw.decode("utf-8", errors="replace"))
            results = []
            seen = set()
            for item in parser.results:
                target = item["url"]
                parsed = urlparse(target)
                if "duckduckgo.com" in (parsed.hostname or ""):
                    target = parse_qs(parsed.query).get("uddg", [target])[0]
                target = unquote(target)
                try:
                    _validate_url(target)
                except (UnsafeURL, ValueError):
                    continue
                if target not in seen:
                    seen.add(target)
                    results.append({"url": target, "title": item["title"], "snippet": item["snippet"]})
                if len(results) >= max(1, min(limit, 6)):
                    break
            return results
        except (OSError, ValueError, URLError, HTTPError):
            return []

    def fetch(self, url: str) -> dict | None:
        try:
            final_url, raw, content_type = self._request(url, "text/html,text/plain,application/json;q=0.8")
            title, content = _extract(raw, content_type)
            if len(content) < 120:
                return None
            return {"url": final_url, "title": title or urlparse(final_url).netloc,
                    "content": content, "confidence": source_score(final_url)}
        except (OSError, ValueError, URLError, HTTPError, UnsafeURL):
            return None


class _SearchParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results = []
        self.current = None
        self.capture = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "")
        if tag == "a" and "result__a" in classes:
            self.current = {"url": attrs.get("href", ""), "title": "", "snippet": ""}
            self.capture = "title"
        elif self.current and tag in ("a", "div", "td") and ("result__snippet" in classes):
            self.capture = "snippet"

    def handle_endtag(self, tag):
        if tag == "a" and self.current and self.capture == "title":
            self.capture = None
            if self.current["url"]:
                self.results.append(self.current)
                self.current = None
        elif tag in ("div", "td") and self.capture == "snippet":
            self.capture = None

    def handle_data(self, data):
        if self.current and self.capture:
            self.current[self.capture] += data


class KnowledgeEngine:
    def __init__(self, store: KnowledgeStore, researcher: WebResearcher | None = None):
        self.store = store
        self.researcher = researcher or WebResearcher()

    @staticmethod
    def _relevance(query: str, page: dict) -> float:
        stop = {
            "avec", "dans", "pour", "comment", "pourquoi", "quelle", "quelles",
            "quel", "quels", "est", "sont", "une", "des", "les", "the", "and",
            "how", "what", "from", "this", "that", "into", "under", "over",
        }
        terms = {w for w in re.findall(r"[\w]{4,}", query.lower(), flags=re.UNICODE) if w not in stop}
        if not terms:
            return 0.0
        haystack = (page.get("title", "") + " " + page.get("content", "")[:MAX_TEXT_CHARS]).lower()
        matched = sum(1 for term in terms if term in haystack)
        return matched / len(terms)

    def research_and_learn(self, query: str) -> dict:
        found = self.researcher.search(query, limit=4)
        fetched = []
        for result in found[:3]:
            page = self.researcher.fetch(result["url"])
            if page:
                page["relevance"] = self._relevance(query, page)
                if page["relevance"] >= 0.20:
                    fetched.append(page)
        if not fetched:
            return {"searched": True, "learned": 0, "sources": []}

        # Auto-ingestion policy: one clearly authoritative source, or at least
        # two distinct hosts with reasonable trust. One random blog is not enough.
        trusted = [p for p in fetched if p["confidence"] >= 0.88]
        distinct = { _host(p["url"]) for p in fetched if p["confidence"] >= 0.55 }
        approved = trusted if trusted else ([p for p in fetched if p["confidence"] >= 0.55] if len(distinct) >= 2 else [])
        confidence = max((p["confidence"] for p in approved), default=0.0)
        if len(approved) >= 2:
            confidence = min(0.94, max(confidence, 0.78 + min(0.08, (len(distinct)-2)*0.04)))
        learned = []
        for page in approved:
            if self.store.add_document(page["url"], page["title"], page["content"], confidence):
                learned.append({"title": page["title"], "url": page["url"], "confidence": confidence})
        return {"searched": True, "learned": len(learned), "sources": learned}
