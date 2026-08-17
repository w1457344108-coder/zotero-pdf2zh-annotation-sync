import assert from "node:assert/strict";
import test from "node:test";

await import("../src/note-links.js");
const { addEnglishLink } = globalThis.PDF2ZHSync;

const SOURCE_URI = "zotero://select/library/items/SOURCE";
const TARGET_URI = "zotero://select/library/items/TARGET";
const SOURCE_HTML = `<p>Keep <a href="${SOURCE_URI}">translated annotation</a> prose.</p>`;

test("link insertion preserves the source link and is idempotent", () => {
  const once = addEnglishLink(SOURCE_HTML, SOURCE_URI, TARGET_URI);
  assert.match(once, new RegExp(SOURCE_URI));
  assert.match(once, new RegExp(TARGET_URI));
  assert.match(once, /\u8bd1\u6587\u6807\u6ce8/);
  assert.match(once, /\u82f1\u6587\u539f\u6587/);
  assert.equal(addEnglishLink(once, SOURCE_URI, TARGET_URI), once);
});

test("unrecognized source link leaves unrelated note HTML untouched", () => {
  const html = "<p>Chinese prose <a href=\"zotero://select/library/items/OTHER\">other</a></p>";
  assert.equal(addEnglishLink(html, SOURCE_URI, TARGET_URI), html);
});

test("annotation links match by annotation key when page parameters differ", () => {
  const source = "zotero://open-pdf/library/items/SOURCEPDF?page=3&annotation=SOURCEANN";
  const existing = '<p><a href="zotero://open-pdf/library/items/SOURCEPDF?page=iii&annotation=SOURCEANN&foo=1">摘录</a></p>';
  const target = "zotero://open-pdf/library/items/TARGETPDF?page=4&annotation=TARGETANN";
  const updated = addEnglishLink(existing, source, target);
  assert.match(updated, /SOURCEANN/);
  assert.match(updated, /TARGETANN/);
});
