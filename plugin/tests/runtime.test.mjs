import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

await import("../src/runtime.js");

const { Runtime } = globalThis.PDF2ZHSync;

const EXPECTED_ROUTES = [
  "/pdf2zh-sync/v1/commit",
  "/pdf2zh-sync/v1/selection",
  "/pdf2zh-sync/v1/snapshot",
  "/pdf2zh-sync/v1/status",
  "/pdf2zh-sync/v1/undo",
];

test("runtime registers and unregisters every endpoint", async () => {
  const endpoints = {};
  const runtime = new Runtime({ Zotero: { Server: { Endpoints: endpoints } } });

  await runtime.start();
  assert.deepEqual(Object.keys(endpoints).sort(), EXPECTED_ROUTES);

  await runtime.stop();
  assert.deepEqual(Object.keys(endpoints), []);
});

test("runtime is exposed as a classic-script global", () => {
  assert.equal(typeof globalThis.PDF2ZHSync.Runtime, "function");
});

test("runtime registers endpoint classes supplied by the protocol factory", async () => {
  const endpoints = {};
  const endpointClass = class {};
  const original = globalThis.PDF2ZHSync.createEndpointClasses;
  globalThis.PDF2ZHSync.createEndpointClasses = () => ({
    status: endpointClass, selection: endpointClass, snapshot: endpointClass, commit: endpointClass, undo: endpointClass,
  });
  try {
    const runtime = new Runtime({ Zotero: { Server: { Endpoints: endpoints } } });
    await runtime.start();
    assert.equal(endpoints["/pdf2zh-sync/v1/status"], endpointClass);
    await runtime.stop();
  } finally {
    globalThis.PDF2ZHSync.createEndpointClasses = original;
  }
});

test("runtime source has no ES module export for Zotero's script loader", async () => {
  const source = await readFile(new URL("../src/runtime.js", import.meta.url), "utf8");
  assert.doesNotMatch(source, /^\s*export\s/m);
});

test("manifest declares the PDF2zh add-on identity", async () => {
  const manifest = JSON.parse(await readFile(new URL("../manifest.json", import.meta.url), "utf8"));
  assert.equal(manifest.browser_specific_settings.gecko.id, "pdf2zh-annotation-sync@codex.local");
});
