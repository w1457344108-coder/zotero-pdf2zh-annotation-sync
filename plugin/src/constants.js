var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

PDF2ZHSync.PROTOCOL_VERSION = 1;
PDF2ZHSync.ROUTE_PREFIX = "/pdf2zh-sync/v1";
PDF2ZHSync.RELATION_PREDICATES = Object.freeze({
  target: "urn:pdf2zh-sync:target",
  source: "urn:pdf2zh-sync:source",
  batch: "urn:pdf2zh-sync:batch",
  state: "urn:pdf2zh-sync:state",
});
