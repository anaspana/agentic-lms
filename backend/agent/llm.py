"""Language models behind one small interface, with a cache.

    complete(system, user, schema, sample) -> JSON text

Providers (set in backend/.env, never committed):
    LLM_PROVIDER=ollama     LLM_MODEL=gemma4:e4b             (local, default model; LLM_THINK=false)
    LLM_PROVIDER=gemini     LLM_MODEL=gemini-flash-latest    GEMINI_API_KEY=...
    LLM_PROVIDER=anthropic  LLM_MODEL=claude-haiku-5-5       ANTHROPIC_API_KEY=...

Every answer is stored in a SQLite cache keyed by provider, model, prompt and sample
number, so running an evaluation again costs nothing and gives the same answers.
`sample` lets one prompt be asked several times (repeats for pass^k).
"""
import hashlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODELS = {
    "ollama": "gemma4:e4b",
    "gemini": "gemini-flash-latest",
    "anthropic": "claude-haiku-5-5",
}


class LLMError(Exception):
    """The model could not be reached or answered with an error. Carries a code."""


def load_env(path: Path = BACKEND_DIR / ".env") -> None:
    """Reads KEY=value lines into the environment, without overriding what is already set."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class OllamaLLM:
    def __init__(self, model: str, url: str = "http://localhost:11434", temperature: float = 0.0,
                 think: bool = False, client: httpx.Client | None = None):
        self.name, self.model, self.url, self.temperature = "ollama", model, url.rstrip("/"), temperature
        # thinking models (Gemma 4 among them) reason at length before answering, which on a CPU
        # takes minutes; for picking one of a few candidates it is switched off by default
        self.think = think
        self.settings = {"temperature": temperature, "think": think}
        self.client = client or httpx.Client(timeout=600)

    def complete(self, system: str, user: str, schema: dict, sample: int = 0) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "format": schema,  # Ollama constrains the output to this JSON schema
            "stream": False,
            "think": self.think,
            "options": {"temperature": self.temperature, "seed": sample},
        }
        try:
            r = self.client.post(f"{self.url}/api/chat", json=body)
        except httpx.HTTPError as e:
            raise LLMError("LLM_UNREACHABLE") from e
        if r.status_code != 200:
            raise LLMError("LLM_ERROR")
        return r.json()["message"]["content"]


class GeminiLLM:
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, model: str, api_key: str, client: httpx.Client | None = None):
        self.name, self.model, self.api_key = "gemini", model, api_key
        self.client = client or httpx.Client(timeout=120)

    def complete(self, system: str, user: str, schema: dict, sample: int = 0) -> str:
        # recent Gemini models no longer take temperature; the schema goes in the prompt
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        try:
            r = self.client.post(self.URL.format(model=self.model), json=body,
                                 headers={"x-goog-api-key": self.api_key})
        except httpx.HTTPError as e:
            raise LLMError("LLM_UNREACHABLE") from e
        if r.status_code == 429:
            raise LLMError("LLM_RATE_LIMITED")
        if r.status_code != 200:
            raise LLMError("LLM_ERROR")
        parts = r.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)


class AnthropicLLM:
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, model: str, api_key: str, temperature: float = 0.0, client: httpx.Client | None = None):
        self.name, self.model, self.api_key, self.temperature = "anthropic", model, api_key, temperature
        self.client = client or httpx.Client(timeout=120)

    def complete(self, system: str, user: str, schema: dict, sample: int = 0) -> str:
        body = {
            "model": self.model,
            "max_tokens": 600,
            "temperature": self.temperature,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        try:
            r = self.client.post(self.URL, json=body, headers=headers)
        except httpx.HTTPError as e:
            raise LLMError("LLM_UNREACHABLE") from e
        if r.status_code == 429:
            raise LLMError("LLM_RATE_LIMITED")
        if r.status_code != 200:
            raise LLMError("LLM_ERROR")
        return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")


class CachedLLM:
    """Wraps a model; the same request is answered from the cache the second time.

    Safe to use from several threads: two requests for the same prompt at once ask the
    model only once (the second waits for the first), and writes to SQLite take a lock.
    """

    def __init__(self, inner, path: Path):
        self.inner, self.name, self.model = inner, inner.name, inner.model
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, answer TEXT, "
                        "seconds REAL, created TEXT)")
        self.hits = self.misses = 0
        self.last_seconds = 0.0
        self._db_lock = threading.Lock()
        self._key_locks: dict[str, threading.Lock] = {}

    def key(self, system, user, schema, sample=0) -> str:
        settings = getattr(self.inner, "settings", {})
        raw = json.dumps([self.name, self.model, settings, system, user, schema, sample], ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()

    def _read(self, key):
        with self._db_lock:
            return self.db.execute("SELECT answer, seconds FROM answers WHERE key = ?", (key,)).fetchone()

    def lookup(self, system: str, user: str, schema: dict, sample: int = 0) -> str | None:
        """The cached answer, or None; never calls the model."""
        row = self._read(self.key(system, user, schema, sample))
        return row[0] if row else None

    def complete(self, system: str, user: str, schema: dict, sample: int = 0) -> str:
        key = self.key(system, user, schema, sample)
        with self._db_lock:
            key_lock = self._key_locks.setdefault(key, threading.Lock())
        with key_lock:
            row = self._read(key)
            if row:
                self.hits += 1
                self.last_seconds = row[1]
                return row[0]
            start = time.perf_counter()
            answer = self.inner.complete(system, user, schema, sample)
            self.last_seconds = time.perf_counter() - start
            with self._db_lock:
                self.db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?, ?, datetime('now'))",
                                (key, answer, self.last_seconds))
                self.db.commit()
                self._key_locks.pop(key, None)
            self.misses += 1
            return answer


def from_env(cache: bool = True):
    """The model configured in the environment (or backend/.env), or None if there is none."""
    load_env()
    provider = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if not provider:
        return None
    model = os.environ.get("LLM_MODEL") or DEFAULT_MODELS.get(provider)
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0"))
    if provider == "ollama":
        think = os.environ.get("LLM_THINK", "false").strip().lower() in ("1", "true", "yes")
        llm = OllamaLLM(model, os.environ.get("OLLAMA_URL", "http://localhost:11434"), temperature, think)
    elif provider == "gemini":
        llm = GeminiLLM(model, os.environ["GEMINI_API_KEY"])
    elif provider == "anthropic":
        llm = AnthropicLLM(model, os.environ["ANTHROPIC_API_KEY"], temperature)
    else:
        raise ValueError(f"Unknown LLM_PROVIDER '{provider}': use ollama, gemini or anthropic")
    if cache:
        llm = CachedLLM(llm, Path(os.environ.get("LLM_CACHE", BACKEND_DIR / "llm_cache.sqlite")))
    return llm
