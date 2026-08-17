var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

class UndoService {
  constructor({ journal, adapter }) {
    this.journal = journal;
    this.adapter = adapter;
  }

  async undoLast({ decisions = {} } = {}) {
    const batch = await this.journal.latestActive();
    if (!batch) return { batchId: null, undone: false, conflicts: [] };
    const conflicts = [];
    for (const postimage of batch.postimages || []) {
      let current = this.adapter.currentJournalFingerprint
        ? await this.adapter.currentJournalFingerprint(postimage.key)
        : await this.adapter.currentFingerprint(postimage.key);
      if (postimage.deleted && current === null) current = "deleted";
      if (current !== postimage.fingerprint && decisions[postimage.key] !== "restore") {
        conflicts.push({ key: postimage.key, code: "target_changed_after_batch" });
      }
    }
    if (conflicts.length) return { batchId: batch.batchId, undone: false, conflicts };
    await this.adapter.reverse(batch);
    await this.journal.markUndone(batch.batchId);
    return { batchId: batch.batchId, undone: true, conflicts: [] };
  }
}

PDF2ZHSync.UndoService = UndoService;
