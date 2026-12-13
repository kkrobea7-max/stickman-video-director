"""Tiny urllib wrapper. Every network call goes through ``request`` so tests can swap it."""

from __future__ import annotations

import json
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


def request(method: str, url: str, *, params=None, json_body=None, form=None, data=None,
            headers=None, timeout: float = 120, ok=(200, 201, 202, 204, 308)) -> Response:
    headers = dict(headers or {})
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    resp = transport(method, url, data, headers, timeout)
    if ok and resp.status not in ok:
        raise HttpError(resp.status, url, resp.body)
    return resp
