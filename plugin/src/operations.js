var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

const ALLOWED = new Set(["create_annotation", "update_annotation", "delete_annotation", "link_annotations", "update_note"]);

class ProtocolError extends Error {
  constructor(code, status = 400) {
    super(code);
    this.name = "ProtocolError";
    this.code = code;
    this.status = status;
  }
}

class OperationService {
  constructor({ adapter, journal } = {}) {
    this.adapter = adapter;
    this.journal = journal;
  }

  async commit(plan) {
    if (!plan || plan.protocolVersion !== (PDF2ZHSync.PROTOCOL_VERSION || 1)) throw new ProtocolError("unsupported_protocol_version", 409);
    if (!plan.sourceKey || !plan.targetKey || !Array.isArray(plan.operations)) throw new ProtocolError("invalid_plan");
    for (const operation of plan.operations) this.validateOperation(operation);
    const context = await this.adapter.validateContext(plan.sourceKey, plan.targetKey);
    if (!context.writable) throw new ProtocolError("library_not_writable", 403);
    for (const operation of plan.operations) await this.adapter.validateOperationContext?.(operation, context);
    await this.checkFingerprints(plan.operations);

    return this.adapter.transaction(async () => {
      const counts = { created: 0, updated: 0, deleted: 0, linked: 0, notes: 0 };
      const preimages = [];
      const postimages = [];
      for (const operation of plan.operations) {
        const outcome = await this.applyOperation(operation, plan);
        for (const [name, amount] of Object.entries(outcome.counts)) counts[name] += amount;
        preimages.push(...(outcome.preimages || []));
        postimages.push(...(outcome.postimages || []));
      }
      const result = {
        batchId: plan.batchId,
        counts,
        preimages: dedupeFirst(preimages),
        postimages: dedupeLast(postimages),
      };
      // Write the journal before the transaction callback resolves so a journal failure rolls back Zotero changes.
      if (this.journal && plan.operations.length) await this.journal.append(result);
      return result;
    });
  }

  validateOperation(operation) {
    if (!operation || !ALLOWED.has(operation.type)) throw new ProtocolError("unsupported_operation");
    if (["update_annotation", "delete_annotation", "update_note"].includes(operation.type) && !operation.key) {
      throw new ProtocolError("invalid_operation");
    }
    if (operation.type === "create_annotation" && (!operation.sourceKey || !operation.annotation)) {
      throw new ProtocolError("invalid_operation");
    }
    if (operation.type === "link_annotations" && (!operation.sourceKey || !operation.targetKey)) {
      throw new ProtocolError("invalid_operation");
    }
  }

  async checkFingerprints(operations) {
    for (const operation of operations) {
      if (!operation.expectedFingerprint) continue;
      const current = await this.adapter.currentFingerprint(operation.key);
      if (current !== operation.expectedFingerprint) throw new ProtocolError("stale_item", 409);
    }
  }

  async applyOperation(operation, plan) {
    switch (operation.type) {
      case "create_annotation": {
        const changes = await this.adapter.createAnnotation(plan.targetKey, operation.annotation, {
          sourceKey: operation.sourceKey,
          batchId: plan.batchId,
        });
        return { counts: { created: 1, updated: 0, deleted: 0, linked: 1, notes: changes.noteCount || 0 }, ...changes };
      }
      case "update_annotation": {
        const changes = await this.adapter.updateAnnotation(operation.key, operation.annotation, { sourceKey: operation.sourceKey });
        return { counts: { created: 0, updated: 1, deleted: 0, linked: 0, notes: 0 }, ...changes };
      }
      case "delete_annotation": {
        const changes = await this.adapter.deleteItem(operation.key);
        return { counts: { created: 0, updated: 0, deleted: 1, linked: 0, notes: 0 }, ...changes };
      }
      case "link_annotations": {
        const changes = await this.adapter.linkAnnotations(operation.sourceKey, operation.targetKey, plan.batchId, operation.mode || "link");
        return { counts: { created: 0, updated: 0, deleted: 0, linked: 1, notes: changes.noteCount || 0 }, ...changes };
      }
      case "update_note": {
        const changes = await this.adapter.updateNote(operation.key, operation.html);
        return { counts: { created: 0, updated: 0, deleted: 0, linked: 0, notes: 1 }, ...changes };
      }
      default:
        throw new ProtocolError("unsupported_operation");
    }
  }
}

function dedupeFirst(items) {
  const seen = new Set();
  return items.filter(item => item?.key && !seen.has(item.key) && seen.add(item.key));
}

function dedupeLast(items) {
  const byKey = new Map();
  for (const item of items) if (item?.key) byKey.set(item.key, item);
  return [...byKey.values()];
}

PDF2ZHSync.ProtocolError = ProtocolError;
PDF2ZHSync.OperationService = OperationService;
PDF2ZHSync.ALLOWED_OPERATION_TYPES = ALLOWED;
