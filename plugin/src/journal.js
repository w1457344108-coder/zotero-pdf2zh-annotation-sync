var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

class ZoteroProfileJournalStorage {
  constructor({ profileDir, PathUtils = globalThis.PathUtils, IOUtils = globalThis.IOUtils } = {}) {
    this.PathUtils = PathUtils;
    this.IOUtils = IOUtils;
    const profilePath = typeof profileDir === "string" ? profileDir : profileDir?.path;
    if (!profilePath || !PathUtils?.join || !IOUtils?.readUTF8 || !IOUtils?.writeUTF8) {
      throw new TypeError("Zotero 9 PathUtils and IOUtils are required for journal storage");
    }
    this.path = PathUtils.join(profilePath, "pdf2zh-annotation-sync-journal.json");
  }

  async read() {
    try {
      return JSON.parse(await this.IOUtils.readUTF8(this.path));
    } catch {
      return { version: 1, batches: [] };
    }
  }

  async writeAtomic(document) {
    await this.IOUtils.writeUTF8(this.path, JSON.stringify(document), { tmpPath: `${this.path}.tmp` });
  }
}

class Journal {
  constructor(storage, { maxBatches = 20 } = {}) {
    this.storage = storage;
    this.maxBatches = maxBatches;
  }

  async append(batch) {
    const document = await this.read();
    const batches = [...document.batches, { ...batch, undone: false }].slice(-this.maxBatches);
    await this.storage.writeAtomic({ version: 1, batches });
    return batches.at(-1);
  }

  async latestActive() {
    const batches = (await this.read()).batches;
    return [...batches].reverse().find(batch => !batch.undone) || null;
  }

  async markUndone(batchId) {
    const document = await this.read();
    const batches = document.batches.map(batch => batch.batchId === batchId ? { ...batch, undone: true, undoneAt: Date.now() } : batch);
    await this.storage.writeAtomic({ version: 1, batches });
  }

  async read() {
    const document = await this.storage.read();
    if (!document || document.version !== 1 || !Array.isArray(document.batches)) return { version: 1, batches: [] };
    return document;
  }
}

PDF2ZHSync.Journal = Journal;
PDF2ZHSync.ZoteroProfileJournalStorage = ZoteroProfileJournalStorage;
