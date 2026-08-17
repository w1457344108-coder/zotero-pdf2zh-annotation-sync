import assert from "node:assert/strict";
import test from "node:test";

await import("../src/snapshot.js");
await import("../src/zotero-adapter.js");

const { SnapshotService, ZoteroAdapter } = globalThis.PDF2ZHSync;

function fakeAdapter({ sourceParent = "PARENT", targetParent = "PARENT", writable = true } = {}) {
  const source = { key: "SOURCE", parentKey: sourceParent, version: 3, libraryID: 1, title: "translated", filePath: "C:/pdf/source.pdf" };
  const target = { key: "TARGET", parentKey: targetParent, version: 5, libraryID: 1, title: "English", filePath: "C:/pdf/target.pdf" };
  return {
    async getAttachment(key) { return key === "SOURCE" ? source : target; },
    async isWritable() { return writable; },
    async getAnnotations(attachment) { return [{
      key: `${attachment.key}-ANN`, type: "highlight", text: "text", version: 2,
      dateModified: "2026-08-17 12:00:00",
      relations: attachment.key === "TARGET" ? {
        "urn:pdf2zh-sync:source": ["zotero://select/library/items/SOURCE-ANN"],
        "urn:pdf2zh-sync:state": ["urn:pdf2zh-sync:state:SOURCE-ANN:sourcefp:targetfp"],
      } : {},
    }]; },
    async getChildNotes() { return [{ key: "NOTE", html: "<p>Chinese</p>", version: 1 }]; },
    itemURI(item) { return `zotero://select/library/items/${item.key}`; },
  };
}

test("snapshot rejects attachments with different parents", async () => {
  const service = new SnapshotService(fakeAdapter({ sourceParent: "A", targetParent: "B" }));
  await assert.rejects(() => service.snapshotContext({ sourceKey: "SOURCE", targetKey: "TARGET" }), /same parent/);
});

test("snapshot returns permission, native item metadata, annotations, and fingerprints", async () => {
  const service = new SnapshotService(fakeAdapter());
  const snapshot = await service.snapshotContext({ sourceKey: "SOURCE", targetKey: "TARGET" });

  assert.equal(snapshot.writable, true);
  assert.equal(snapshot.source.filePath, "C:/pdf/source.pdf");
  assert.equal(snapshot.target.parentKey, "PARENT");
  assert.equal(snapshot.source.annotations[0].fingerprint.length, 64);
  assert.equal(snapshot.source.annotations[0].dateModified, "2026-08-17 12:00:00");
  assert.equal(snapshot.source.fingerprint.length, 64);
  assert.equal(snapshot.notes[0].uri, "zotero://select/library/items/NOTE");
  assert.deepEqual(snapshot.mappingStates, [{ sourceKey: "SOURCE-ANN", targetKey: "TARGET-ANN", sourceFingerprint: "sourcefp", targetFingerprint: "targetfp" }]);
});

test("snapshot refuses missing or non-writable attachments", async () => {
  await assert.rejects(
    () => new SnapshotService({ ...fakeAdapter(), async getAttachment() { return null; } }).snapshotContext({ sourceKey: "SOURCE", targetKey: "TARGET" }),
    /not found/,
  );
  const snapshot = await new SnapshotService(fakeAdapter({ writable: false })).snapshotContext({ sourceKey: "SOURCE", targetKey: "TARGET" });
  assert.equal(snapshot.writable, false);
});

test("Zotero adapter awaits selected attachment metadata", async () => {
  const parent = { key: "PARENT", libraryID: 1, getAttachments() { return [1, 2]; } };
  const item = { key: "SOURCE", parentKey: "PARENT", libraryID: 1, version: 2, isAttachment() { return true; }, getDisplayTitle() { return "Paper-dual"; }, attachmentContentType: "application/pdf", async getFilePath() { return "C:/source.pdf"; } };
  const target = { key: "TARGET", parentKey: "PARENT", libraryID: 1, version: 3, isAttachment() { return true; }, getDisplayTitle() { return "Full Text PDF"; }, attachmentContentType: "application/pdf", async getFilePath() { return "C:/target.pdf"; } };
  const byKey = { PARENT: parent, SOURCE: item, TARGET: target };
  const adapter = new ZoteroAdapter({
    getActiveZoteroPane() { return { getSelectedItems() { return [item]; } }; },
    Libraries: { getAll() { return [{ libraryID: 1 }]; } },
    Items: {
      getByLibraryAndKey(libraryID, key) { return byKey[key] || null; },
      async getAsync() { return [item, target]; },
    },
  });
  const selection = await adapter.getSelection();
  assert.equal(selection.selection[0].filePath, "C:/source.pdf");
  assert.equal(selection.contexts[0].sourceKey, "SOURCE");
  assert.equal(selection.contexts[0].targetKey, "TARGET");
});

test("annotation normalization matches Zotero 9 saveFromJSON requirements", () => {
  const normalized = globalThis.PDF2ZHSync.normalizeAnnotationJSON({
    type: "image",
    comment: "中文",
    pageLabel: "1",
    color: "#ffd400",
    tags: ["重要", { name: "方法" }],
    position: { pageIndex: 0, rects: [[10, 20, 30, 40]], regenerateImagePreview: true },
  }, { keyGenerator: () => "NEWKEY01" });
  assert.equal(normalized.key, "NEWKEY01");
  assert.deepEqual(normalized.tags, [{ name: "重要" }, { name: "方法" }]);
  assert.equal(normalized.position.regenerateImagePreview, undefined);
  assert.match(normalized.sortIndex, /^00000\|/);
});
