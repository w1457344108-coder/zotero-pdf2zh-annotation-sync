var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

const ROUTES = {
  status: { method: "GET", fields: [], write: false },
  selection: { method: "GET", fields: [], write: false },
  snapshot: { method: "POST", fields: ["protocolVersion", "sourceKey", "targetKey"], required: ["protocolVersion", "sourceKey", "targetKey"], write: false },
  commit: { method: "POST", fields: ["protocolVersion", "plan"], required: ["protocolVersion", "plan"], write: true },
  undo: { method: "POST", fields: ["protocolVersion", "batchId", "decisions"], required: ["protocolVersion"], write: true },
};

function createEndpointClasses({ security, Zotero, selectionService, snapshotService, operationService, undoService }) {
  return Object.fromEntries(Object.entries(ROUTES).map(([name, definition]) => [
    name,
    class {
      init(request) {
        request ||= {};
        if (request.method !== definition.method) return response(405, "method_not_allowed");
        const result = PDF2ZHSync.validateRequest(
          { ...request, security },
          { fields: definition.fields, required: definition.required || [], write: definition.write },
        );
        if (result.status !== 200) return response(result.status, result.code);
        if (name === "status") {
          return response(200, {
            protocolVersion: PDF2ZHSync.PROTOCOL_VERSION || 1,
            zoteroVersion: Zotero?.version,
            sessionToken: security.token,
            capabilities: ["selection", "snapshot", "commit", "undo"],
          });
        }
        if (name === "selection" && selectionService) {
          return Promise.resolve(selectionService.getSelection()).then(selection => response(200,
            Array.isArray(selection)
              ? { protocolVersion: PDF2ZHSync.PROTOCOL_VERSION || 1, selection }
              : { protocolVersion: PDF2ZHSync.PROTOCOL_VERSION || 1, ...selection },
          ));
        }
        if (name === "snapshot" && snapshotService) return resolve(snapshotService.snapshotContext(result.value), 200);
        if (name === "commit" && operationService) {
          return resolve(operationService.commit({ ...result.value.plan, protocolVersion: result.value.protocolVersion }), 200);
        }
        if (name === "undo" && undoService) return resolve(undoService.undoLast(result.value), 200);
        return response(501, "not_implemented");
      }
    },
  ]));
}

function resolve(value, status) {
  return Promise.resolve(value).then(body => response(status, body)).catch(error => {
    const code = error.code || "internal_error";
    return response(error.status || 500, code);
  });
}

function response(status, body) {
  return [status, { "Content-Type": "application/json" }, JSON.stringify(typeof body === "string" ? { error: body, code: body } : body)];
}

PDF2ZHSync.createEndpointClasses = createEndpointClasses;
