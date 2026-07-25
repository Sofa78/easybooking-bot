from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "__pycache__", "outputs", "work", ".pytest_cache"}
FORBIDDEN_NAMES = {".env", "easybooking.db", "demo.db"}
SECRET_PATTERNS = {
    "Telegram token": re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{30,}\b"),
    "Stripe live key": re.compile(r"\bsk_live_[A-Za-z0-9]{16,}\b"),
    "private key": re.compile(r"-----BEGIN (?:RSA )?PRIVATE KEY-----"),
}
TEXT_SUFFIXES = {".py", ".md", ".txt", ".toml", ".html", ".css", ".js", ".json", ".yml", ".yaml"}


def main() -> int:
    problems: list[str] = []
    for path in ROOT.rglob("*"):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts) or not path.is_file():
            continue
        if path.name in FORBIDDEN_NAMES:
            problems.append(f"Запрещённый файл: {path.relative_to(ROOT)}")
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name != ".env.example":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                problems.append(f"Похож на секрет ({label}): {path.relative_to(ROOT)}")
    if problems:
        print("Проверка не пройдена:")
        print("\n".join(f"- {problem}" for problem in problems))
        return 1
    print("Безопасность: секреты и рабочие базы не обнаружены.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
