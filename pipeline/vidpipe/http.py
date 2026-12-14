"""Tiny urllib wrapper. Every network call goes through ``request`` so tests can swap it."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field


@dataclass
class Response:
    status: int
    body: bytes
    headers: dict = field(default_factory=dict)

    def json(self):
        return json.loads(self.body.decode("utf-8")) if self.body else {}

    def header(self, name: str) -> str | None:
        for key, value in self.headers.items():
            if key.lower() == name.lower():
                return value
        return None


class HttpError(RuntimeError):
    def __init__(self, status: int, url: str, body: bytes):
        self.status = status
        self.url = url
        self.body = body
        text = body.decode("utf-8", "replace")[:500]
        super().__init__(f"HTTP {status} from {url.split('?')[0]}: {text}")


def _urlopen(method, url, data, headers, timeout):
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return Response(resp.status, resp.read(), dict(resp.headers.items()))
    except urllib.error.HTTPError as err:
        return Response(err.code, err.read(), dict(err.headers.items()) if err.headers else {})


# Tests replace this with a fake transport: transport(method, url, data, headers, timeout) -> Response
transport = _urlopen
sleep = time.sleep

RETRY_STATUSES = (429, 500, 502, 503, 504)


def _send(method, url, data, headers, timeout, retries):
    """Retry transient failures with exponential backoff (1s, 2s, 4s...).

    Only used for GET by default: re-sending an upload or a publish call could
    post the same video twice. Pattern from Verticals v3's ``retry.py`` (MIT).
    """
    for attempt in range(retries + 1):
        try:
            resp = transport(method, url, data, headers, timeout)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == retries:
                raise
        else:
            if resp.status not in RETRY_STATUSES or attempt == retries:
                return resp
        sleep(2 ** attempt)


def request(method: str, url: str, *, params=None, json_body=None, form=None, data=None,
            headers=None, timeout: float = 120, ok=(200, 201, 202, 204, 308),
            retries: int | None = None) -> Response:
    headers = dict(headers or {})
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    if retries is None:
        retries = 2 if method == "GET" else 0
    resp = _send(method, url, data, headers, timeout, retries)
    if ok and resp.status not in ok:
        raise HttpError(resp.status, url, resp.body)
    return resp
