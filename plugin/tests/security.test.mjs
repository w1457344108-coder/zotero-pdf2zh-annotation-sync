import assert from "node:assert/strict";
import test from "node:test";

await import("../src/security.js");
await import("../src/endpoints.js");

const { SessionSecurity, createEndpointClasses } = globalThis.PDF2ZHSync;

test("commit rejects missing token and browser origin", () => {
  const security = new SessionSecurity(() => "token-1");

  assert.equal(
    security.authorize({ headers: {}, method: "POST" }, { write: true }).status,
    401,
  );
  assert.equal(
    security.authorize({ headers: { origin: "https://example.com", "x-pdf2zh-sync-token": "token-1" } }, { write: true }).status,
    403,
  );
  assert.equal(
    security.authorize({ headers: { "x-pdf2zh-sync-token": "token-1" } }, { write: true }).code,
    "missing_client_header",
  );
});

test("endpoint rejects wrong methods, non-JSON bodies, stale protocols, and unknown fields", () => {
  const endpoints = createEndpointClasses({ security: new SessionSecurity(() => "token-1") });
  const endpoint = new endpoints.snapshot();

  assert.equal(endpoint.init({ method: "GET" })[0], 405);
  assert.equal(endpoint.init({ method: "POST", body: "not json" })[0], 400);
  assert.equal(endpoint.init({ method: "POST", body: JSON.stringify({ protocolVersion: 2 }) })[0], 409);
  assert.equal(endpoint.init({ method: "POST", body: JSON.stringify({ protocolVersion: 1, path: "C:\\secret" }) })[0], 400);
});

test("status exposes the Zotero version and session token while commit requires declarative known operations", () => {
  const endpoints = createEndpointClasses({ security: new SessionSecurity(() => "token-1"), Zotero: { version: "9.0.6" } });
  const status = new endpoints.status().init({ method: "GET" });
  const commit = new endpoints.commit();

  assert.equal(status[0], 200);
  const statusBody = JSON.parse(status[2]);
  assert.equal(statusBody.protocolVersion, 1);
  assert.equal(statusBody.zoteroVersion, "9.0.6");
  assert.equal(statusBody.sessionToken, "token-1");
  assert.deepEqual(statusBody.capabilities, ["selection", "snapshot", "commit", "undo"]);
  const headers = { "x-pdf2zh-sync-token": "token-1", "x-pdf2zh-sync-client": "codex-local" };
  assert.equal(commit.init({ method: "POST", headers, body: JSON.stringify({ protocolVersion: 1, plan: { operations: [{ type: "shell" }] } }) })[0], 400);
  assert.equal(commit.init({ method: "POST", headers, body: JSON.stringify({ protocolVersion: 1, plan: { sourceKey: "SOURCE", targetKey: "TARGET", operations: [] } }) })[0], 501);
});

test("every endpoint uses Zotero's single-request dispatch contract", () => {
  const endpoints = createEndpointClasses({ security: new SessionSecurity(() => "token-1") });

  for (const endpoint of Object.values(endpoints)) {
    assert.equal(endpoint.prototype.init.length, 1);
  }
});

test("snapshot delegates a validated attachment pair to its read-only service", async () => {
  const endpoints = createEndpointClasses({
    security: new SessionSecurity(() => "token-1"),
    snapshotService: { async snapshotContext(pair) { return { ...pair, writable: false }; } },
  });
  const result = await new endpoints.snapshot().init({
    method: "POST",
    body: JSON.stringify({ protocolVersion: 1, sourceKey: "SOURCE", targetKey: "TARGET" }),
  });
  assert.equal(result[0], 200);
  assert.deepEqual(JSON.parse(result[2]), { protocolVersion: 1, sourceKey: "SOURCE", targetKey: "TARGET", writable: false });
});

test("live Zotero request shape accepts parsed JSON data and null GET data", async () => {
  const endpoints = createEndpointClasses({
    security: new SessionSecurity(() => "token-1"),
    Zotero: { version: "9.0.6" },
    snapshotService: { async snapshotContext(pair) { return pair; } },
  });
  assert.equal(new endpoints.status().init({ method: "GET", data: null })[0], 200);
  const result = await new endpoints.snapshot().init({
    method: "POST",
    data: { protocolVersion: 1, sourceKey: "SOURCE", targetKey: "TARGET" },
    headers: {},
  });
  assert.equal(result[0], 200);
  assert.deepEqual(JSON.parse(result[2]), { protocolVersion: 1, sourceKey: "SOURCE", targetKey: "TARGET" });
});

test("selection returns a versioned response envelope", async () => {
  const endpoints = createEndpointClasses({
    security: new SessionSecurity(() => "token-1"),
    selectionService: { async getSelection() { return [{ key: "SOURCE" }]; } },
  });
  const result = await new endpoints.selection().init({ method: "GET" });
  assert.deepEqual(JSON.parse(result[2]), { protocolVersion: 1, selection: [{ key: "SOURCE" }] });
});

test("commit inherits the checked outer protocol version", async () => {
  let received;
  const endpoints = createEndpointClasses({
    security: new SessionSecurity(() => "token-1"),
    operationService: { async commit(plan) { received = plan; return { counts: {} }; } },
  });
  const result = await new endpoints.commit().init({
    method: "POST",
    headers: { "x-pdf2zh-sync-token": "token-1", "x-pdf2zh-sync-client": "codex-local" },
    body: JSON.stringify({ protocolVersion: 1, plan: { sourceKey: "SOURCE", targetKey: "TARGET", operations: [] } }),
  });
  assert.equal(result[0], 200);
  assert.equal(received.protocolVersion, 1);
});

test("commit rejects unknown nested plan and operation fields", () => {
  const endpoints = createEndpointClasses({ security: new SessionSecurity(() => "token-1") });
  const headers = { "x-pdf2zh-sync-token": "token-1", "x-pdf2zh-sync-client": "codex-local" };
  const basePlan = { sourceKey: "SOURCE", targetKey: "TARGET", operations: [] };
  assert.equal(new endpoints.commit().init({
    method: "POST", headers, data: { protocolVersion: 1, plan: { ...basePlan, script: "bad" } },
  })[0], 400);
  assert.equal(new endpoints.commit().init({
    method: "POST", headers, data: {
      protocolVersion: 1,
      plan: { ...basePlan, operations: [{ type: "create_annotation", sourceKey: "A", annotation: {}, path: "C:/secret" }] },
    },
  })[0], 400);
});
