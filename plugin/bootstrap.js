var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

async function startup({ rootURI }) {
  Services.scriptloader.loadSubScript(rootURI + "src/constants.js");
  Services.scriptloader.loadSubScript(rootURI + "src/security.js");
  Services.scriptloader.loadSubScript(rootURI + "src/endpoints.js");
  Services.scriptloader.loadSubScript(rootURI + "src/zotero-adapter.js");
  Services.scriptloader.loadSubScript(rootURI + "src/snapshot.js");
  Services.scriptloader.loadSubScript(rootURI + "src/operations.js");
  Services.scriptloader.loadSubScript(rootURI + "src/note-links.js");
  Services.scriptloader.loadSubScript(rootURI + "src/journal.js");
  Services.scriptloader.loadSubScript(rootURI + "src/undo.js");
  Services.scriptloader.loadSubScript(rootURI + "src/runtime.js");
  PDF2ZHSync.runtime = new PDF2ZHSync.Runtime({ Zotero, rootURI });
  await PDF2ZHSync.runtime.start();
}

async function shutdown() {
  if (PDF2ZHSync.runtime) {
    await PDF2ZHSync.runtime.stop();
    delete PDF2ZHSync.runtime;
  }
}

function install() {}

function uninstall() {}
