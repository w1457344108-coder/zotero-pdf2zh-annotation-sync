from __future__ import annotations

import json
from typing import Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import PROTOCOL_VERSION


class PluginError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None, code: str | None = None):
        super().__init__(message)
        self.status = status
        self.code = code


class PluginClient:
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:23119/pdf2zh-sync/v1",
        *,
        timeout: float = 15.0,
        opener: Callable = urlopen,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._opener = opener
        self._session_token: str | None = None

    def _request(
        self,
        route: str,
        *,
        method: str = "GET",
        payload: Mapping[str, object] | None = None,
        write: bool = False,
    ) -> dict[str, object]:
        if write and not self._session_token:
            self.status()
        data = None if payload is None else json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers = {
            "Accept": "application/json",
            "X-PDF2ZH-Sync-Client": "codex-local",
            "X-PDF2ZH-Sync-Protocol": str(PROTOCOL_VERSION),
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        if write:
            headers["X-PDF2ZH-Sync-Token"] = str(self._session_token)
        request = Request(f"{self.base_url}/{route.lstrip('/')}", data=data, headers=headers, method=method)
        try:
            with self._opener(request, timeout=self.timeout) as response:
                raw = response.read()
                status = int(getattr(response, "status", 200))
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace") if getattr(exc, "fp", None) else ""
            code = None
            try:
                code = json.loads(body).get("code") if body else None
            except json.JSONDecodeError:
                pass
            raise PluginError(f"Zotero plugin HTTP {exc.code}: {code or exc.reason}", status=exc.code, code=code) from exc
        except URLError as exc:
            raise PluginError(f"cannot reach Zotero PDF2zh Sync plugin: {exc.reason}") from exc
        if not 200 <= status < 300:
            raise PluginError(f"Zotero plugin returned HTTP {status}", status=status)
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PluginError("Zotero plugin returned invalid JSON") from exc
        if not isinstance(result, dict):
            raise PluginError("Zotero plugin response must be a JSON object")
        if "protocolVersion" in result and int(result["protocolVersion"]) != PROTOCOL_VERSION:
            raise PluginError(
                f"plugin protocol version {result['protocolVersion']} is incompatible with required version {PROTOCOL_VERSION}"
            )
        return result

    def status(self) -> dict[str, object]:
        result = self._request("status")
        if "protocolVersion" not in result:
            raise PluginError("status response is missing protocol version")
        token = result.get("sessionToken")
        if token:
            self._session_token = str(token)
        return result

    def selection(self) -> dict[str, object]:
        return self._request("selection")

    def snapshot(self, source_key: str, target_key: str) -> dict[str, object]:
        return self._request(
            "snapshot",
            method="POST",
            payload={"protocolVersion": PROTOCOL_VERSION, "sourceKey": source_key, "targetKey": target_key},
        )

    def commit(self, plan: Mapping[str, object]) -> dict[str, object]:
        return self._request(
            "commit",
            method="POST",
            payload={"protocolVersion": PROTOCOL_VERSION, "plan": dict(plan)},
            write=True,
        )

    def undo(self, *, batch_id: str | None = None, decisions: Mapping[str, str] | None = None) -> dict[str, object]:
        payload: dict[str, object] = {"protocolVersion": PROTOCOL_VERSION, "decisions": dict(decisions or {})}
        if batch_id:
            payload["batchId"] = batch_id
        return self._request("undo", method="POST", payload=payload, write=True)
