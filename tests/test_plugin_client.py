import json
from urllib.error import HTTPError

import pytest

from pdf2zh_sync.plugin_client import PluginClient, PluginError


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_status_and_write_headers_are_versioned_and_authenticated():
    requests = []

    def opener(request, timeout):
        requests.append((request, timeout))
        if request.full_url.endswith("/status"):
            return FakeResponse({"protocolVersion": 1, "sessionToken": "token-1"})
        return FakeResponse({"status": "committed", "counts": {"created": 1}})

    client = PluginClient(opener=opener)
    status = client.status()
    result = client.commit({"protocolVersion": 1, "operations": []})
    assert status["sessionToken"] == "token-1"
    assert result["status"] == "committed"
    write_request = requests[-1][0]
    headers = {key.lower(): value for key, value in write_request.header_items()}
    assert headers["x-pdf2zh-sync-token"] == "token-1"
    assert headers["x-pdf2zh-sync-client"] == "codex-local"
    assert headers["content-type"] == "application/json"


def test_snapshot_uses_strict_structured_json_body():
    captured = []

    def opener(request, timeout):
        captured.append(request)
        return FakeResponse({"protocolVersion": 1, "source": {}, "target": {}})

    client = PluginClient(opener=opener)
    client.snapshot("SOURCE01", "TARGET01")
    assert json.loads(captured[0].data) == {"protocolVersion": 1, "sourceKey": "SOURCE01", "targetKey": "TARGET01"}


def test_protocol_mismatch_and_http_error_are_clear():
    client = PluginClient(opener=lambda request, timeout: FakeResponse({"protocolVersion": 2}))
    with pytest.raises(PluginError, match="protocol version"):
        client.status()

    def fail(request, timeout):
        raise HTTPError(request.full_url, 409, "Conflict", {}, None)

    with pytest.raises(PluginError, match="HTTP 409"):
        PluginClient(opener=fail).status()
