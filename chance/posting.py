# SPDX-License-Identifier: GPL-3.0-or-later
"""Posting: drafts, receipts and the HTTP form encoder (DraftPost / PostReceipt
in lib/sites/imageboard_site.dart)."""
from __future__ import annotations

import mimetypes
import secrets
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import net


@dataclass
class DraftFile:
    path: str
    spoiler: bool = False
    filename: str | None = None      # name sent to the site (defaults to the file's name)

    @property
    def send_name(self) -> str:
        return self.filename or Path(self.path).name


@dataclass
class DraftPost:
    board: str
    thread_id: int | None            # None = new thread
    text: str = ""
    name: str = ""
    options: str = ""                # the "email" field (sage, noko...)
    subject: str = ""
    files: list[DraftFile] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"board": self.board, "thread_id": self.thread_id, "text": self.text, "name": self.name,
                "options": self.options, "subject": self.subject,
                "files": [f.__dict__ for f in self.files]}

    @classmethod
    def from_dict(cls, d: dict) -> "DraftPost":
        d = dict(d)
        d["files"] = [DraftFile(**f) for f in d.get("files") or []]
        return cls(**d)


@dataclass
class PostReceipt:
    board: str
    thread_id: int
    post_id: int
    password: str = ""


class PostFailed(Exception):
    pass


class CaptchaNeeded(Exception):
    """The site asked for a captcha we can answer natively (see .request)."""

    def __init__(self, request):
        super().__init__("captcha")
        self.request = request


class WebPostingRequired(Exception):
    """The site needs a real browser (Cloudflare, hCaptcha, Turnstile, 4chan's captcha…)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# --- captcha requests the UI can show natively ------------------------------

@dataclass
class TextQuestion:
    question: str
    field: str                      # form field that receives the answer


@dataclass
class ImageCaptcha:
    image: bytes
    field: str
    extra_fields: dict = field(default_factory=dict)


def random_password(n: int = 12) -> str:
    return secrets.token_hex(n // 2)


def encode_multipart(fields: dict, files: dict[str, DraftFile]) -> tuple[bytes, str]:
    boundary = "----ChanceGTK" + secrets.token_hex(12)
    out = []
    for k, v in fields.items():
        if v is None:
            continue
        out.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n".encode())
        out.append(str(v).encode("utf-8"))
        out.append(b"\r\n")
    for k, f in files.items():
        if f is None:
            out.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"\"\r\n"
                       "Content-Type: application/octet-stream\r\n\r\n\r\n".encode())
            continue
        name = f.send_name.replace('"', "_")
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        out.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{name}\"\r\n"
                   f"Content-Type: {ctype}\r\n\r\n".encode("utf-8"))
        out.append(Path(f.path).read_bytes())
        out.append(b"\r\n")
    out.append(f"--{boundary}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={boundary}"


@dataclass
class FormResponse:
    status: int
    url: str                         # final URL after redirects
    body: str
    redirected: bool


def post_form(url: str, fields: dict, files: dict, headers: dict | None = None) -> FormResponse:
    """POST multipart through the shared cookie jar. Follows redirects and
    reports the final URL (vichan redirects to the new post)."""
    fx = net._fixture_path(url)
    if fx is not None:
        # Tests: echo a canned answer from DIR/host/path.response if present
        resp = fx.with_name(fx.name + ".response")
        net.LAST_FIXTURE_POST = {"url": url, "fields": fields, "files": {k: (f.send_name if f else None)
                                                                          for k, f in files.items()}}
        if resp.is_file():
            return FormResponse(200, url, resp.read_text(), False)
        raise net.HTTPError(404, url)
    body, ctype = encode_multipart(fields, files)
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "User-Agent": net.USER_AGENT, "Content-Type": ctype, **(headers or {})})
    try:
        with net._opener.open(req, timeout=120) as r:
            text = r.read().decode("utf-8", "replace")
            return FormResponse(r.status, r.geturl(), text, r.geturl() != url)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace") if e.fp else ""
        return FormResponse(e.code, url, text, False)
