"""FTC Events API client: HTTP Basic auth and an If-Modified-Since disk cache.

The key lives only here, read from the environment (FTC_API_USER, FTC_API_KEY).
https://ftc-api.firstinspires.org
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_V2 = "https://ftc-api.firstinspires.org/v2.0"


class MissingKey(RuntimeError):
    pass


def load_dotenv(path: str | Path = ".env") -> None:
    """Read KEY=value lines from a local .env (gitignored) without overriding real env vars."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class FTCClient:
    def __init__(self, cache_dir: str | Path = ".cache/api", user: str | None = None,
                 key: str | None = None, timeout: int = 30):
        load_dotenv()
        user = user or os.environ.get("FTC_API_USER")
        key = key or os.environ.get("FTC_API_KEY")
        if not user or not key:
            raise MissingKey("Set FTC_API_USER and FTC_API_KEY (free key from "
                             "https://ftc-api.firstinspires.org).")
        token = base64.b64encode(f"{user}:{key}".encode()).decode()
        self._auth = f"Basic {token}"
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self.calls = self.not_modified = 0

    def get(self, path: str, params: dict | None = None, base: str = BASE_V2):
        url = f"{base}/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        slot = self.cache / hashlib.sha1(url.encode()).hexdigest()
        body_file, meta_file = slot.with_suffix(".json"), slot.with_suffix(".meta")
        req = urllib.request.Request(url, headers={
            "Authorization": self._auth, "Accept": "application/json",
            "User-Agent": "ftc-locks/0.1"})
        if body_file.exists() and meta_file.exists():
            req.add_header("If-Modified-Since", meta_file.read_text().strip())
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
                last_mod = resp.headers.get("Last-Modified")
        except urllib.error.HTTPError as err:
            if err.code == 304 and body_file.exists():
                self.not_modified += 1
                return json.loads(body_file.read_text())
            if err.code == 404:
                return None
            raise
        data = json.loads(raw) if raw else None
        body_file.write_text(json.dumps(data))
        if last_mod:
            meta_file.write_text(last_mod)
        return data
