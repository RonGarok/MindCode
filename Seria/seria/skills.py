from pathlib import Path
import re

SKILL_DIR = Path(__file__).resolve().parents[1] / "skills"
FOUNDATION = ["fundamentals.md"]

def choose_skills(prompt: str, limit: int = 4) -> list[str]:
    text = prompt.lower()
    chosen = list(FOUNDATION)
    rules = [
        (("python", "pip", "django", "flask"), "python.md"),
        (("javascript", "typescript", "node", "react"), "javascript.md"),
        (("php", "pdo", "sqlite"), "php.md"),
        (("html", "css", "dom"), "web.md"),
        (("bug", "erreur", "traceback", "debug"), "debug.md"),
        (("documentation", "readme", "explique"), "documentation.md"),
    ]
    for terms, filename in rules:
        if any(term in text for term in terms) and filename not in chosen:
            chosen.append(filename)
    return chosen[:max(1, limit)]

def load_skills(prompt: str, limit: int = 4, max_chars: int = 12000) -> str:
    parts = []
    used = 0
    for name in choose_skills(prompt, limit):
        path = SKILL_DIR / name
        if not path.is_file():
            continue
        content = path.read_text(encoding="utf-8")
        remaining = max_chars - used
        if remaining <= 0:
            break
        parts.append(content[:remaining])
        used += min(len(content), remaining)
    return "\n\n".join(parts)
