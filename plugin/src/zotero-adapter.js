var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

const ANNOTATION_TYPES = new Set(["highlight", "underline", "note", "image", "ink", "text"]);

function protocolError(code, status = 400) {
  if (PDF2ZHSync.ProtocolError) return new PDF2ZHSync.ProtocolError(code, status);
  const error = new Error(code);
  error.code = code;
  error.status = status;
  return error;
}

function relationPredicates() {
  return PDF2ZHSync.RELATION_PREDICATES || {
    target: "urn:pdf2zh-sync:target",
    source: "urn:pdf2zh-sync:source",
    batch: "urn:pdf2zh-sync:batch",
    state: "urn:pdf2zh-sync:state",
  };
}

function deepClone(value) {
  return JSON.parse(JSON.stringify(value));
}

function normalizeAnnotationJSON(annotation, { key, keyGenerator } = {}) {
  if (!annotation || !ANNOTATION_TYPES.has(annotation.type) || !annotation.position || typeof annotation.position !== "object") {
    throw protocolError("invalid_annotation");
  }
  const generatedKey = key || annotation.key || keyGenerator?.();
  if (!generatedKey) throw protocolError("annotation_key_unavailable", 500);
  const position = deepClone(annotation.position);
  delete position.regenerateImagePreview;
  validatePosition(position);
  const pageIndex = Number(position.pageIndex);
  const tags = (annotation.tags || []).map(tag => {
    const name = typeof tag === "string" ? tag : tag?.name ?? tag?.tag;
    if (typeof name !== "string" || !name) throw protocolError("invalid_annotation_tag");
    return { name };
  });
  const normalized = {
    key: generatedKey,
    type: annotation.type,
    comment: String(annotation.comment || ""),
    color: String(annotation.color || "#ffd400"),
    pageLabel: String(annotation.pageLabel || (Number.isInteger(pageIndex) ? pageIndex + 1 : "")),
    sortIndex: String(annotation.sortIndex || makeSortIndex(position, generatedKey)),
    position,
    tags,
  };
  if (["highlight", "underline"].includes(annotation.type)) normalized.text = String(annotation.text || "");
  return normalized;
}

function validatePosition(position) {
  if (!Number.isInteger(Number(position.pageIndex)) || Number(position.pageIndex) < 0) {
    throw protocolError("invalid_annotation_position");
  }
  for (const rect of position.rects || []) {
    if (!Array.isArray(rect) || rect.length !== 4 || rect.some(value => !Number.isFinite(Number(value)))) {
      throw protocolError("invalid_annotation_position");
    }
    if (Number(rect[2]) < Number(rect[0]) || Number(rect[3]) < Number(rect[1])) {
      throw protocolError("invalid_annotation_position");
    }
  }
  for (const path of position.paths || []) {
    if (!Array.isArray(path) || path.length < 2 || path.length % 2 || path.some(value => !Number.isFinite(Number(value)))) {
      throw protocolError("invalid_annotation_position");
    }
  }
  if (!position.rects?.length && !position.paths?.length) throw protocolError("invalid_annotation_position");
}

function makeSortIndex(position, key) {
  const page = String(Number(position.pageIndex)).padStart(5, "0");
  const rect = position.rects?.[0];
  const path = position.paths?.[0];
  const y = rect ? Number(rect[3]) : path ? Number(path[1]) : 0;
  const vertical = String(Math.max(0, 999999 - Math.round(y * 100))).padStart(6, "0");
  return `${page}|${vertical}|${key}`;
}

class ZoteroAdapter {
  constructor(Zotero) {
    this.Zotero = Zotero;
  }

  findItem(key, libraryID = null) {
    if (!key) return null;
    if (libraryID !== null && libraryID !== undefined) {
      return this.Zotero.Items.getByLibraryAndKey(Number(libraryID), key) || null;
    }
    const matches = (this.Zotero.Libraries.getAll() || [])
      .map(library => this.Zotero.Items.getByLibraryAndKey(library.libraryID, key))
      .filter(Boolean);
    if (matches.length > 1) throw protocolError("ambiguous_item_key", 409);
    return matches[0] || null;
  }

  async getSelection() {
    const pane = this.Zotero.getActiveZoteroPane();
    const selectedItems = pane?.getSelectedItems?.() || [];
    const selection = await Promise.all(selectedItems.map(item => this.itemMetadata(item)));
    const contexts = [];
    for (const selected of selectedItems) {
      const parent = selected.isAttachment?.()
        ? this.findItem(selected.parentKey, selected.libraryID)
        : selected;
      if (!parent?.getAttachments) continue;
      const attachmentIDs = parent.getAttachments() || [];
      const attachments = await this.Zotero.Items.getAsync(attachmentIDs);
      const pdfs = attachments.filter(item => item?.isAttachment?.() && item.attachmentContentType === "application/pdf");
      const translated = pdfs.filter(item => isTranslatedTitle(item.getDisplayTitle?.() || ""));
      const selectedSources = selected.isAttachment?.() && translated.includes(selected) ? [selected] : translated;
      const targets = pdfs.filter(item => !translated.includes(item));
      for (const source of selectedSources) {
        const context = {
          parentKey: parent.key,
          sourceKey: source.key,
          sourceTitle: source.getDisplayTitle?.() || "",
          sourceKind: /dual/i.test(source.getDisplayTitle?.() || "") ? "dual" : "mono",
          targetCandidates: await Promise.all(targets.map(item => this.itemMetadata(item))),
        };
        if (targets.length === 1) {
          context.targetKey = targets[0].key;
          context.targetTitle = targets[0].getDisplayTitle?.() || "";
        }
        contexts.push(context);
      }
    }
    return { selection, contexts };
  }

  async getAttachment(key) {
    const item = this.findItem(key);
    if (!item || !item.isAttachment?.()) return null;
    return this.itemMetadata(item);
  }

  async itemMetadata(item) {
    const parent = item.parentKey && this.findItem(item.parentKey, item.libraryID);
    return {
      key: item.key,
      parentKey: item.parentKey || parent?.key,
      libraryID: item.libraryID,
      version: item.version,
      title: item.getDisplayTitle?.() || "",
      contentType: item.attachmentContentType || "",
      filePath: item.isAttachment?.() ? await item.getFilePath?.() : null,
    };
  }

  async isWritable(libraryID) {
    return Boolean(this.Zotero.Libraries.get(libraryID)?.editable);
  }

  async getAnnotations(attachment) {
    const item = this.findItem(attachment.key, attachment.libraryID);
    const annotations = await this.Zotero.Items.getAsync(item.getAnnotations());
    return Promise.all(annotations.map(async annotation => ({
      ...await this.Zotero.Annotations.toJSON(annotation),
      key: annotation.key,
      version: annotation.version,
      relations: annotation.getRelations(),
    })));
  }

  async getChildNotes(parentKey) {
    const parent = this.findItem(parentKey);
    const notes = await this.Zotero.Items.getAsync(parent.getNotes());
    return notes.map(note => ({ key: note.key, version: note.version, html: note.getNote(), relations: note.getRelations() }));
  }

  itemURI(item) {
    const resolved = item?.key ? this.findItem(item.key, item.libraryID) || item : item;
    return this.Zotero.URI.getItemURI(resolved);
  }

  annotationLink(item) {
    const attachment = this.findItem(item.parentKey, item.libraryID);
    const prefix = this.Zotero.API.getLibraryPrefix(item.libraryID);
    const page = encodeURIComponent(item.annotationPageLabel || "");
    return `zotero://open-pdf/${prefix}/items/${attachment.key}?page=${page}&annotation=${item.key}`;
  }

  async validateContext(sourceKey, targetKey) {
    const [source, target] = await Promise.all([this.getAttachment(sourceKey), this.getAttachment(targetKey)]);
    if (!source || !target || !source.parentKey || source.parentKey !== target.parentKey || source.libraryID !== target.libraryID) {
      throw protocolError("invalid_attachment_context");
    }
    return { source, target, writable: await this.isWritable(source.libraryID) };
  }

  async validateOperationContext(operation, context) {
    if (operation.type === "create_annotation") {
      const source = this.findItem(operation.sourceKey, context.source.libraryID);
      if (!source?.isAnnotation?.() || source.parentKey !== context.source.key) throw protocolError("source_annotation_outside_context");
      return;
    }
    if (operation.type === "link_annotations") {
      const source = this.findItem(operation.sourceKey, context.source.libraryID);
      const target = this.findItem(operation.targetKey, context.target.libraryID);
      if (!source?.isAnnotation?.() || source.parentKey !== context.source.key || !target?.isAnnotation?.() || target.parentKey !== context.target.key) {
        throw protocolError("annotation_outside_context");
      }
      return;
    }
    const item = this.findItem(operation.key, context.target.libraryID);
    if (!item) throw protocolError("item_not_found", 404);
    if (["update_annotation", "delete_annotation"].includes(operation.type)
      && (!item.isAnnotation?.() || item.parentKey !== context.target.key)) {
      throw protocolError("target_annotation_outside_context");
    }
    if (operation.type === "update_note" && (!item.isNote?.() || item.parentKey !== context.source.parentKey)) {
      throw protocolError("note_outside_context");
    }
  }

  async currentFingerprint(key) {
    const item = this.findItem(key);
    if (!item) return null;
    if (item.isAnnotation?.()) {
      return PDF2ZHSync.fingerprintAnnotation({
        ...await this.Zotero.Annotations.toJSON(item),
        relations: item.getRelations(),
      });
    }
    if (item.isNote?.()) return PDF2ZHSync.fingerprintNote({ html: item.getNote(), relations: item.getRelations() });
    return null;
  }

  async currentJournalFingerprint(key) {
    const snapshot = await this.captureItem(key);
    return snapshot?.fingerprint || null;
  }

  async captureItem(key) {
    const item = this.findItem(key);
    if (!item) return null;
    let snapshot;
    if (item.isAnnotation?.()) {
      snapshot = {
        kind: "annotation",
        key: item.key,
        libraryID: item.libraryID,
        parentKey: item.parentKey,
        data: await this.Zotero.Annotations.toJSON(item),
        relations: item.getRelations(),
      };
    } else if (item.isNote?.()) {
      snapshot = {
        kind: "note",
        key: item.key,
        libraryID: item.libraryID,
        parentKey: item.parentKey,
        html: item.getNote(),
        relations: item.getRelations(),
      };
    } else {
      return null;
    }
    snapshot.fingerprint = PDF2ZHSync.fingerprintValue?.(snapshot) || JSON.stringify(snapshot);
    return snapshot;
  }

  async transaction(callback) {
    return this.Zotero.DB.executeTransaction(callback);
  }

  async createAnnotation(targetKey, annotation, { sourceKey, batchId } = {}) {
    const attachment = this.findItem(targetKey);
    if (!attachment?.isAttachment?.()) throw protocolError("target_attachment_not_found", 404);
    const json = normalizeAnnotationJSON(annotation, {
      keyGenerator: () => this.Zotero.DataObjectUtilities.generateKey(),
    });
    const sourcePreimage = sourceKey ? await this.captureItem(sourceKey) : null;
    const item = await this.Zotero.Annotations.saveFromJSON(attachment, json);
    const notePreimages = sourceKey ? await this.linkPairAndNotes(sourceKey, item.key, batchId) : [];
    const postimages = [await this.captureItem(item.key)];
    if (sourceKey) postimages.push(await this.captureItem(sourceKey));
    for (const preimage of notePreimages) postimages.push(await this.captureItem(preimage.key));
    postimages[0].created = true;
    return { preimages: [sourcePreimage, ...notePreimages].filter(Boolean), postimages: postimages.filter(Boolean), noteCount: notePreimages.length };
  }

  async updateAnnotation(key, annotation, { sourceKey } = {}) {
    const item = this.findItem(key);
    if (!item?.isAnnotation?.()) throw protocolError("annotation_not_found", 404);
    const preimage = await this.captureItem(key);
    const attachment = this.findItem(item.parentKey, item.libraryID);
    const saved = await this.Zotero.Annotations.saveFromJSON(
      attachment,
      normalizeAnnotationJSON(annotation, { key, keyGenerator: () => key }),
    );
    if (sourceKey) await this.refreshMappingState(sourceKey, saved.key);
    return { preimages: [preimage], postimages: [await this.captureItem(saved.key)] };
  }

  async deleteItem(key) {
    const item = this.findItem(key);
    if (!item) throw protocolError("item_not_found", 404);
    const preimage = await this.captureItem(key);
    await item.eraseTx();
    return { preimages: [preimage], postimages: [{ key, fingerprint: "deleted", deleted: true }] };
  }

  async linkAnnotations(sourceKey, targetKey, batchId, mode = "link") {
    const preimages = [await this.captureItem(sourceKey), await this.captureItem(targetKey)].filter(Boolean);
    let notePreimages = [];
    if (mode === "unlink") await this.unlinkPair(sourceKey, targetKey);
    else notePreimages = await this.linkPairAndNotes(sourceKey, targetKey, batchId);
    const postimages = [await this.captureItem(sourceKey), await this.captureItem(targetKey)];
    for (const preimage of notePreimages) postimages.push(await this.captureItem(preimage.key));
    return { preimages: [...preimages, ...notePreimages], postimages: postimages.filter(Boolean), noteCount: notePreimages.length };
  }

  async updateNote(key, html) {
    const note = this.findItem(key);
    if (!note?.isNote?.()) throw protocolError("note_not_found", 404);
    const preimage = await this.captureItem(key);
    note.setNote(String(html));
    await note.saveTx();
    return { preimages: [preimage], postimages: [await this.captureItem(key)] };
  }

  async linkPairAndNotes(sourceKey, targetKey, batchId) {
    const source = this.findItem(sourceKey);
    const target = this.findItem(targetKey, source?.libraryID);
    if (!source?.isAnnotation?.() || !target?.isAnnotation?.()) throw protocolError("annotation_not_found", 404);
    const predicates = relationPredicates();
    source.addRelation(predicates.target, this.itemURI(target));
    target.addRelation(predicates.source, this.itemURI(source));
    if (batchId) target.addRelation(predicates.batch, `urn:pdf2zh-sync:batch:${batchId}`);
    await Promise.all([source.saveTx(), target.saveTx()]);
    await this.refreshMappingState(sourceKey, targetKey);
    return this.updateLinkedNotes(source, target);
  }

  async refreshMappingState(sourceKey, targetKey) {
    const source = this.findItem(sourceKey);
    const target = this.findItem(targetKey, source?.libraryID);
    if (!source || !target) return;
    const predicate = relationPredicates().state;
    const prefix = `urn:pdf2zh-sync:state:${source.key}:`;
    for (const value of target.getRelationsByPredicate(predicate) || []) {
      if (value.startsWith(prefix)) target.removeRelation(predicate, value);
    }
    const sourceFingerprint = await this.currentFingerprint(source.key);
    const targetFingerprint = await this.currentFingerprint(target.key);
    target.addRelation(predicate, `${prefix}${sourceFingerprint}:${targetFingerprint}`);
    await target.saveTx();
  }

  async unlinkPair(sourceKey, targetKey) {
    const source = this.findItem(sourceKey);
    const target = this.findItem(targetKey, source?.libraryID);
    if (!target) return;
    const predicates = relationPredicates();
    if (source) {
      source.removeRelation(predicates.target, this.itemURI(target));
      target.removeRelation(predicates.source, this.itemURI(source));
      await source.saveTx();
    }
    const prefix = `urn:pdf2zh-sync:state:${sourceKey}:`;
    for (const value of target.getRelationsByPredicate(predicates.state) || []) {
      if (value.startsWith(prefix)) target.removeRelation(predicates.state, value);
    }
    await target.saveTx();
  }

  async updateLinkedNotes(source, target) {
    const sourceAttachment = this.findItem(source.parentKey, source.libraryID);
    const parent = sourceAttachment?.parentKey && this.findItem(sourceAttachment.parentKey, source.libraryID);
    if (!parent?.getNotes || !PDF2ZHSync.addEnglishLink) return [];
    const notes = await this.Zotero.Items.getAsync(parent.getNotes());
    const sourceURI = this.annotationLink(source);
    const targetURI = this.annotationLink(target);
    const preimages = [];
    for (const note of notes) {
      const html = note.getNote();
      const updated = PDF2ZHSync.addEnglishLink(html, sourceURI, targetURI);
      if (updated === html) continue;
      preimages.push(await this.captureItem(note.key));
      note.setNote(updated);
      await note.saveTx();
    }
    return preimages;
  }

  async reverse(batch) {
    await this.transaction(async () => {
      const preimageKeys = new Set((batch.preimages || []).map(item => item.key));
      for (const postimage of [...(batch.postimages || [])].reverse()) {
        if (postimage?.created && !preimageKeys.has(postimage.key)) {
          const item = this.findItem(postimage.key);
          if (item) await item.eraseTx();
        }
      }
      for (const preimage of [...(batch.preimages || [])].reverse()) {
        await this.restoreItem(preimage);
      }
    });
  }

  async restoreItem(snapshot) {
    if (snapshot.kind === "annotation") {
      const attachment = this.findItem(snapshot.parentKey, snapshot.libraryID);
      const item = await this.Zotero.Annotations.saveFromJSON(
        attachment,
        normalizeAnnotationJSON(snapshot.data, { key: snapshot.key, keyGenerator: () => snapshot.key }),
      );
      item.setRelations(snapshot.relations || {});
      await item.saveTx();
      return;
    }
    if (snapshot.kind === "note") {
      const note = this.findItem(snapshot.key, snapshot.libraryID);
      if (!note) throw protocolError("cannot_restore_missing_note", 409);
      note.setNote(snapshot.html);
      note.setRelations(snapshot.relations || {});
      await note.saveTx();
    }
  }
}

function isTranslatedTitle(title) {
  return /(?:^|[-_\s])(mono|dual)(?:$|[-_\s])|pdf2zh|译文|翻译/i.test(title);
}

PDF2ZHSync.ZoteroAdapter = ZoteroAdapter;
PDF2ZHSync.normalizeAnnotationJSON = normalizeAnnotationJSON;
PDF2ZHSync.makeAnnotationSortIndex = makeSortIndex;
