var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

class SnapshotService {
  constructor(adapter) {
    this.adapter = adapter;
  }

  async snapshotContext({ sourceKey, targetKey }) {
    const [source, target] = await Promise.all([
      this.adapter.getAttachment(sourceKey),
      this.adapter.getAttachment(targetKey),
    ]);
    if (!source || !target) throw new Error("source or target attachment not found");
    if (!source.parentKey || source.parentKey !== target.parentKey) {
      throw new Error("source and target attachments must have the same parent");
    }
    if (source.libraryID !== target.libraryID) throw new Error("source and target attachments must have the same library");

    const [writable, sourceAnnotations, targetAnnotations, notes] = await Promise.all([
      this.adapter.isWritable(source.libraryID),
      this.adapter.getAnnotations(source),
      this.adapter.getAnnotations(target),
      this.adapter.getChildNotes(source.parentKey),
    ]);
    const sourceSnapshot = await annotationSnapshot(this.adapter, source, sourceAnnotations);
    const targetSnapshot = await annotationSnapshot(this.adapter, target, targetAnnotations);
    return {
      protocolVersion: PDF2ZHSync.PROTOCOL_VERSION || 1,
      writable: Boolean(writable),
      source: sourceSnapshot,
      target: targetSnapshot,
      mappingStates: mappingStates(targetSnapshot.annotations),
      notes: (notes || []).map(note => ({
        ...note,
        uri: this.adapter.itemURI(note),
        fingerprint: fingerprintNote(note),
      })),
    };
  }
}

async function annotationSnapshot(adapter, attachment, annotations) {
  return {
    key: attachment.key,
    parentKey: attachment.parentKey,
    libraryID: attachment.libraryID,
    version: attachment.version,
    title: attachment.title,
    contentType: attachment.contentType,
    filePath: attachment.filePath,
    uri: adapter.itemURI(attachment),
    fingerprint: fingerprint({
      key: attachment.key,
      parentKey: attachment.parentKey,
      version: attachment.version,
      contentType: attachment.contentType,
      filePath: attachment.filePath,
    }),
    annotations: (annotations || []).map(annotation => ({
      ...annotation,
      uri: adapter.itemURI(annotation),
      fingerprint: fingerprintAnnotation(annotation),
    })),
  };
}

function fingerprintAnnotation(annotation) {
  return fingerprint({
    type: annotation.type,
    text: annotation.text,
    comment: annotation.comment,
    color: annotation.color,
    pageLabel: annotation.pageLabel,
    position: annotation.position,
    tags: annotation.tags,
    relations: nonSyncRelations(annotation.relations),
  });
}

function fingerprintNote(note) {
  return fingerprint({ html: note.html, relations: note.relations });
}

function nonSyncRelations(relations = {}) {
  return Object.fromEntries(Object.entries(relations).filter(([predicate]) => !predicate.startsWith("urn:pdf2zh-sync:")));
}

function mappingStates(annotations = []) {
  const predicate = PDF2ZHSync.RELATION_PREDICATES?.state || "urn:pdf2zh-sync:state";
  const prefix = "urn:pdf2zh-sync:state:";
  const result = [];
  for (const annotation of annotations) {
    for (const value of annotation.relations?.[predicate] || []) {
      if (!value.startsWith(prefix)) continue;
      const [sourceKey, sourceFingerprint, targetFingerprint] = value.slice(prefix.length).split(":");
      if (!sourceKey || !sourceFingerprint || !targetFingerprint) continue;
      result.push({ sourceKey, targetKey: annotation.key, sourceFingerprint, targetFingerprint });
    }
  }
  return result;
}

function fingerprint(value) {
  const input = stableJSON(value);
  let hash = 2166136261;
  for (let index = 0; index < input.length; index += 1) {
    hash ^= input.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  const chunk = (hash >>> 0).toString(16).padStart(8, "0");
  return chunk.repeat(8);
}

function stableJSON(value) {
  if (Array.isArray(value)) return `[${value.map(stableJSON).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map(key => `${JSON.stringify(key)}:${stableJSON(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

PDF2ZHSync.SnapshotService = SnapshotService;
PDF2ZHSync.fingerprintAnnotation = fingerprintAnnotation;
PDF2ZHSync.fingerprintNote = fingerprintNote;
PDF2ZHSync.fingerprintValue = fingerprint;
PDF2ZHSync.mappingStates = mappingStates;
