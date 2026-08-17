import assert from "node:assert/strict";
import test from "node:test";

await import("../src/journal.js");
await import("../src/undo.js");
const { Journal, UndoService, ZoteroProfileJournalStorage } = globalThis.PDF2ZHSync;

function memoryStore() {
  let value = { version: 1, batches: [] };
  return { async read() { return value; }, async writeAtomic(next) { value = next; }, value: () => value };
}

test("journal retains the twenty most recent batches", async () => {
  const store = memoryStore();
  const journal = new Journal(store);
  for (let number = 0; number < 21; number += 1) await journal.append({ batchId: `batch-${number}` });
  assert.equal(store.value().batches.length, 20);
  assert.equal(store.value().batches[0].batchId, "batch-1");
});

test("undo refuses to overwrite a post-commit edit", async () => {
  const store = memoryStore();
  const journal = new Journal(store);
  await journal.append({ batchId: "batch-1", postimages: [{ key: "TARGET", fingerprint: "post" }], preimages: [{ key: "TARGET" }] });
  const service = new UndoService({ journal, adapter: { async currentJournalFingerprint() { return "changed"; }, async reverse() { throw new Error("must not run"); } } });
  const result = await service.undoLast({});
  assert.equal(result.conflicts[0].code, "target_changed_after_batch");
});

test("undo reverses an unchanged batch and records the result", async () => {
  const store = memoryStore();
  const journal = new Journal(store);
  await journal.append({ batchId: "batch-1", postimages: [{ key: "TARGET", fingerprint: "post" }], preimages: [{ key: "TARGET" }] });
  const calls = [];
  const service = new UndoService({ journal, adapter: { async currentJournalFingerprint() { return "post"; }, async reverse(batch) { calls.push(batch.batchId); } } });
  const result = await service.undoLast({});
  assert.deepEqual(result, { batchId: "batch-1", undone: true, conflicts: [] });
  assert.deepEqual(calls, ["batch-1"]);
});

test("profile storage uses Zotero 9 PathUtils and IOUtils", async () => {
  const calls = [];
  const storage = new ZoteroProfileJournalStorage({
    profileDir: "C:/profile",
    PathUtils: { join: (...parts) => parts.join("/") },
    IOUtils: {
      async readUTF8(path) {
        calls.push(["readUTF8", path]);
        return '{"version":1,"batches":[{"batchId":"batch-1"}]}';
      },
      async writeUTF8(path, value, options) {
        calls.push(["writeUTF8", path, value, options]);
      },
    },
  });

  assert.deepEqual(await storage.read(), { version: 1, batches: [{ batchId: "batch-1" }] });
  await storage.writeAtomic({ version: 1, batches: [] });
  assert.deepEqual(calls, [
    ["readUTF8", "C:/profile/pdf2zh-annotation-sync-journal.json"],
    ["writeUTF8", "C:/profile/pdf2zh-annotation-sync-journal.json", "{\"version\":1,\"batches\":[]}", { tmpPath: "C:/profile/pdf2zh-annotation-sync-journal.json.tmp" }],
  ]);
});
