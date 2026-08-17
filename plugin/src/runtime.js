const namespace = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

const DEFAULT_ROUTE_PREFIX = "/pdf2zh-sync/v1";
const ENDPOINT_NAMES = ["status", "selection", "snapshot", "commit", "undo"];

class Runtime {
  constructor({ Zotero, rootURI, services } = {}) {
    this.Zotero = Zotero;
    this.rootURI = rootURI;
    this.services = services || {};
    this.registeredRoutes = [];
    this.security = this.services.security || (namespace.SessionSecurity ? new namespace.SessionSecurity() : null);
  }

  async start() {
    const endpoints = this.Zotero.Server.Endpoints;
    const prefix = namespace.ROUTE_PREFIX || DEFAULT_ROUTE_PREFIX;

    for (const name of ENDPOINT_NAMES) {
      const route = `${prefix}/${name}`;
      endpoints[route] = this.endpointClasses()[name];
      this.registeredRoutes.push(route);
    }
  }

  endpointClasses() {
    if (namespace.createEndpointClasses) {
      const adapter = this.services.adapter || (namespace.ZoteroAdapter && new namespace.ZoteroAdapter(this.Zotero));
      const snapshotService = this.services.snapshotService || (adapter && namespace.SnapshotService && new namespace.SnapshotService(adapter));
      const journal = this.services.journal || this.createJournal();
      const operationService = this.services.operationService || (adapter && namespace.OperationService && new namespace.OperationService({ adapter, journal }));
      const undoService = this.services.undoService || (journal && adapter && namespace.UndoService && new namespace.UndoService({ journal, adapter }));
      return namespace.createEndpointClasses({
        security: this.security,
        Zotero: this.Zotero,
        selectionService: this.services.selectionService || adapter,
        snapshotService,
        operationService,
        undoService,
      });
    }
    return Object.fromEntries(ENDPOINT_NAMES.map(name => [name, class {
      init() {
        return [500, { "Content-Type": "application/json" }, JSON.stringify({ error: "endpoint_dependencies_not_loaded" })];
      }
    }]));
  }

  createJournal() {
    if (!namespace.Journal || !namespace.ZoteroProfileJournalStorage || !this.Zotero.Profile?.dir) return null;
    return new namespace.Journal(new namespace.ZoteroProfileJournalStorage({ profileDir: this.Zotero.Profile.dir }));
  }

  async stop() {
    const endpoints = this.Zotero.Server.Endpoints;
    for (const route of this.registeredRoutes) {
      delete endpoints[route];
    }
    this.registeredRoutes = [];
  }
}

namespace.Runtime = Runtime;
