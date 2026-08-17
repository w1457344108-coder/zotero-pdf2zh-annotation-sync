import assert from "node:assert/strict";
import test from "node:test";

await import("../src/operations.js");
const { OperationService, ProtocolError } = globalThis.PDF2ZHSync;

function fakeAdapter({ fingerprint = "current" } = {}) {
  const calls = [];
  return {
    calls,
    async validateContext() { return { writable: true }; },
    async validateOperationContext() {},
    async currentFingerprint() { return fingerprint; },
    async transaction(callback) { return callback(); },
    async createAnnotation(targetKey, annotation, context) { calls.push(["create", targetKey, annotation, context]); return { preimages: [], postimages: [{ key: "NEW", fingerprint: "post", created: true }], noteCount: 0 }; },
    async updateAnnotation(key, annotation) { calls.push(["update", key, annotation]); return { preimages: [{ key, fingerprint: "pre" }], postimages: [{ key, fingerprint: "post" }] }; },
    async deleteItem(key) { calls.push(["delete", key]); return { preimages: [{ key, fingerprint: "pre" }], postimages: [{ key, fingerprint: "deleted", deleted: true }] }; },
    async linkAnnotations(sourceKey, targetKey, batchId) { calls.push(["link", sourceKey, targetKey, batchId]); return { preimages: [], postimages: [{ key: targetKey, fingerprint: "post" }], noteCount: 0 }; },
    async updateNote(key, html) { calls.push(["note", key, html]); return { preimages: [{ key, fingerprint: "pre" }], postimages: [{ key, fingerprint: "post" }] }; },
  };
}

test("commit rejects a stale plan before writing", async () => {
  const adapter = fakeAdapter({ fingerprint: "changed" });
  const service = new OperationService({ adapter });
  await assert.rejects(
    () => service.commit({ protocolVersion: 1, sourceKey: "SOURCE", targetKey: "TARGET", operations: [{ type: "update_annotation", key: "ANN", expectedFingerprint: "prepared", annotation: {} }] }),
    error => error instanceof ProtocolError && error.code === "stale_item",
  );
  assert.deepEqual(adapter.calls, []);
});

test("commit applies declarative allowed operations in one transaction", async () => {
  const adapter = fakeAdapter();
  const service = new OperationService({ adapter });
  const result = await service.commit({
    protocolVersion: 1,
    sourceKey: "SOURCE",
    targetKey: "TARGET",
    batchId: "batch-1",
    operations: [
      { type: "create_annotation", sourceKey: "SOURCE-ANN", annotation: { type: "highlight" } },
      { type: "link_annotations", sourceKey: "SOURCE-ANN", targetKey: "TARGET-ANN" },
    ],
  });
  assert.deepEqual(result.counts, { created: 1, updated: 0, deleted: 0, linked: 2, notes: 0 });
  assert.deepEqual(adapter.calls.map(([name]) => name), ["create", "link"]);
  assert.deepEqual(adapter.calls[0][3], { sourceKey: "SOURCE-ANN", batchId: "batch-1" });
});

test("commit rejects operation types outside the allow-list", async () => {
  const service = new OperationService({ adapter: fakeAdapter() });
  await assert.rejects(
    () => service.commit({ protocolVersion: 1, sourceKey: "SOURCE", targetKey: "TARGET", operations: [{ type: "execute_script" }] }),
    error => error instanceof ProtocolError && error.code === "unsupported_operation",
  );
});
