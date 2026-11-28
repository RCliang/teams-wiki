"""Feishu Open API client for drive folders and docx cloud docs.

Calls the documented endpoints only:

- ``POST https://accounts.feishu.cn/oauth/v3/token``
- ``GET https://open.feishu.cn/open-apis/drive/v1/files``
- ``GET https://open.feishu.cn/open-apis/docx/v1/documents/:document_id``
- ``GET https://open.feishu.cn/open-apis/docx/v1/documents/:document_id/blocks``
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from typing import Callable

from teams_wiki.config import ConfigError
from teams_wiki.errors import WikiError

TOKEN_URL = "https://accounts.feishu.cn/oauth/v3/token"
OPEN_API_BASE = "https://open.feishu.cn"
FOLDER_PAGE_SIZE = 200
BLOCK_PAGE_SIZE = 500

CREDENTIAL_NAMES = ("FEISHU_APP_ID", "FEISHU_APP_SECRET")
PERMISSION_HINT = (
    "The custom app needs one folder-list permission "
    "(drive:drive, drive:drive:readonly, or space:document:retrieve) "
    "and docx:document:readonly to read new cloud docs. "
    "Grant the app access to those drive folders and documents."
)

RequestJson = Callable[[str, str, dict[str, str], dict | None], dict]


class FeishuError(WikiError):
    """A documented Feishu API call failed."""


def missing_credential_message(missing: list[str]) -> str:
    names = ", ".join(missing)
    return f"missing Feishu app credential {names}. {PERMISSION_HINT}"


class HttpFeishuClient:
    """Tenant-token client. Pagination stays inside the list methods."""

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        *,
        request_json: RequestJson | None = None,
        clock: Callable[[], float] | None = None,
    ):
        self._app_id = app_id
        self._app_secret = app_secret
        self._request_json = request_json or _urlopen_json
        self._clock = clock or time.monotonic
        self._access_token = ""
        self._deadline = 0.0

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> HttpFeishuClient:
        env = os.environ if environ is None else environ
        missing = [name for name in CREDENTIAL_NAMES if not str(env.get(name, "")).strip()]
        if missing:
            raise ConfigError([missing_credential_message(missing)])
        return cls(str(env["FEISHU_APP_ID"]).strip(), str(env["FEISHU_APP_SECRET"]).strip())

    def list_folder_files(self, folder_token: str) -> list[dict]:
        """Return every child of one folder. The API is not recursive."""

        files: list[dict] = []
        page_token: str | None = None
        seen: list[str] = []
        while True:
            query = {
                "folder_token": folder_token,
                "page_size": str(FOLDER_PAGE_SIZE),
            }
            if page_token:
                query["page_token"] = page_token
            data = self._open(
                "GET",
                "/open-apis/drive/v1/files",
                query,
            )
            page = data.get("files", [])
            if not isinstance(page, list):
                raise FeishuError(
                    f"Feishu folder list for {folder_token} returned no files array"
                )
            files.extend(item for item in page if isinstance(item, dict))
            if not data.get("has_more"):
                return files
            next_token = data.get("next_page_token")
            if not isinstance(next_token, str) or not next_token or next_token in seen:
                raise FeishuError(
                    f"Feishu folder list for {folder_token} returned has_more "
                    "without a new next_page_token"
                )
            seen.append(next_token)
            page_token = next_token

    def get_document(self, document_id: str) -> dict:
        data = self._open("GET", f"/open-apis/docx/v1/documents/{_path_token(document_id)}")
        document = data.get("document")
        if not isinstance(document, dict):
            raise FeishuError(f"Feishu document {document_id} returned no document object")
        return document

    def list_blocks(self, document_id: str) -> list[dict]:
        blocks: list[dict] = []
        page_token: str | None = None
        seen: list[str] = []
        path = f"/open-apis/docx/v1/documents/{_path_token(document_id)}/blocks"
        while True:
            query = {
                "page_size": str(BLOCK_PAGE_SIZE),
                "document_revision_id": "-1",
            }
            if page_token:
                query["page_token"] = page_token
            data = self._open("GET", path, query)
            page = data.get("items", [])
            if not isinstance(page, list):
                raise FeishuError(f"Feishu blocks for {document_id} returned no items array")
            blocks.extend(item for item in page if isinstance(item, dict))
            if not data.get("has_more"):
                return blocks
            next_token = data.get("page_token")
            if not isinstance(next_token, str) or not next_token or next_token in seen:
                raise FeishuError(
                    f"Feishu blocks for {document_id} returned has_more without a new page_token"
                )
            seen.append(next_token)
            page_token = next_token

    def _open(self, method: str, path: str, query: dict[str, str] | None = None) -> dict:
        url = OPEN_API_BASE + path
        if query:
            url = url + "?" + urllib.parse.urlencode(query)
        payload = self._request_json(
            method,
            url,
            {
                "Authorization": f"Bearer {self._token()}",
                "Content-Type": "application/json; charset=utf-8",
            },
            None,
        )
        return _data(payload, f"{method} {path}")

    def _token(self) -> str:
        now = self._clock()
        if self._access_token and now < self._deadline:
            return self._access_token
        payload = self._request_json(
            "POST",
            TOKEN_URL,
            {"Content-Type": "application/json; charset=utf-8"},
            {
                "grant_type": "client_credentials",
                "client_id": self._app_id,
                "client_secret": self._app_secret,
            },
        )
        _raise_if_failed(payload, "POST /oauth/v3/token")
        token = payload.get("access_token")
        expires_in = payload.get("expires_in")
        if not isinstance(token, str) or not token or isinstance(expires_in, bool):
            raise FeishuError("Feishu token response did not include access_token and expires_in")
        try:
            lifetime = int(expires_in)
        except (TypeError, ValueError) as exc:
            raise FeishuError("Feishu token response did not include access_token and expires_in") from exc
        if lifetime <= 0:
            raise FeishuError("Feishu token response did not include access_token and expires_in")
        self._access_token = token
        self._deadline = now + lifetime
        return token


def _path_token(document_id: str) -> str:
    return urllib.parse.quote(document_id, safe="")


def _data(payload: dict, call: str) -> dict:
    _raise_if_failed(payload, call)
    data = payload.get("data")
    if not isinstance(data, dict):
        raise FeishuError(f"Feishu API {call} returned no data object")
    return data


def _raise_if_failed(payload: dict, call: str) -> None:
    code = payload.get("code")
    if code == 0:
        return
    detail = payload.get("msg") or payload.get("error_description") or payload.get("error")
    if not isinstance(detail, str) or not detail:
        detail = "unknown error"
    raise FeishuError(f"Feishu API {call} failed ({code}): {detail}")


def _urlopen_json(method: str, url: str, headers: dict[str, str], body: dict | None) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        payload = _parse_json(raw, f"{method} {url}")
        if payload.get("code") not in (0, None):
            return payload
        raise FeishuError(f"Feishu API {method} {url} failed (HTTP {exc.code})") from exc
    except urllib.error.URLError as exc:
        raise FeishuError(f"Feishu API {method} {url} failed: {exc.reason}") from exc
    return _parse_json(raw, f"{method} {url}")


def _parse_json(raw: str, call: str) -> dict:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise FeishuError(f"Feishu API {call} returned non-JSON") from exc
    if not isinstance(payload, dict):
        raise FeishuError(f"Feishu API {call} returned non-JSON")
    return payload
