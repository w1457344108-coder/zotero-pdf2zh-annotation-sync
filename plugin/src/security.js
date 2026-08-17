var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

const PROTOCOL_VERSION = PDF2ZHSync.PROTOCOL_VERSION || 1;
const ALLOWED_OPERATION_TYPES = new Set([
  "create_annotation",
  "update_annotation",
  "delete_annotation",
  "link_annotations",
  "update_note",
]);

class SessionSecurity {
  constructor(randomToken) {
    this.randomToken = randomToken || defaultToken;
    this.token = this.issueToken();
  }

  issueToken() {
    this.token = String(this.randomToken());
    return this.token;
  }

  authorize(data = {}, { write = false } = {}) {
    const headers = data.headers || {};
    const origin = header(headers, "origin");
    if (origin) return { status: 403, code: "browser_origin_rejected" };
    if (write && header(headers, "x-pdf2zh-sync-token") !== this.token) {
      return { status: 401, code: "invalid_session_token" };
    }
    if (write && header(headers, "x-pdf2zh-sync-client") !== "codex-local") {
      return { status: 401, code: "missing_client_header" };
    }
    return { status: 200 };
  }
}

function validateRequest(request = {}, { fields = [], required = [], write = false } = {}) {
  const authorization = request.security.authorize(request, { write });
  if (authorization.status !== 200) return authorization;

  const body = request.body === undefined ? request.data : request.body;
  if ((body === undefined || body === null) && fields.length === 0) return { status: 200, value: {} };

  let value;
  if (typeof body === "string") {
    try {
      value = JSON.parse(body);
    } catch {
      return invalid("invalid_json");
    }
  } else {
    value = body;
  }
  if (!isPlainObject(value)) return invalid("invalid_json");

  const allowed = new Set(fields);
  for (const key of Object.keys(value)) {
    if (!allowed.has(key)) return invalid("unknown_field");
  }
  if (value.protocolVersion !== PROTOCOL_VERSION) {
    return { status: 409, code: "unsupported_protocol_version" };
  }
  if (required.some(key => !Object.hasOwn(value, key))) return invalid("missing_field");
  if (value.plan !== undefined) {
    const planValidation = validatePlan(value.plan);
    if (planValidation) return invalid(planValidation);
  }
  return { status: 200, value };
}

function validatePlan(plan) {
  if (!isPlainObject(plan)) return "invalid_plan";
  const allowedPlanFields = new Set([
    "protocolVersion", "sourceKey", "targetKey", "parentKey", "batchId",
    "snapshotFingerprint", "operations",
  ]);
  if (Object.keys(plan).some(key => !allowedPlanFields.has(key))) return "unknown_plan_field";
  if (!plan.sourceKey || !plan.targetKey || !Array.isArray(plan.operations)) return "invalid_plan";
  for (const operation of plan.operations) {
    const error = validateOperation(operation);
    if (error) return error;
  }
  return null;
}

function validateOperation(operation) {
  if (!isPlainObject(operation) || !ALLOWED_OPERATION_TYPES.has(operation.type)) return "unsupported_operation";
  const common = ["type", "key", "expectedFingerprint", "sourceKey", "targetKey", "sourceFingerprint", "mode"];
  const typeFields = {
    create_annotation: ["annotation"],
    update_annotation: ["annotation"],
    delete_annotation: [],
    link_annotations: [],
    update_note: ["html"],
  };
  const allowed = new Set([...common, ...typeFields[operation.type]]);
  if (Object.keys(operation).some(key => !allowed.has(key))) return "unknown_operation_field";
  if (["create_annotation", "update_annotation"].includes(operation.type) && !isPlainObject(operation.annotation)) {
    return "invalid_annotation";
  }
  if (["update_annotation", "delete_annotation", "update_note"].includes(operation.type) && !operation.key) {
    return "invalid_operation";
  }
  if (operation.type === "link_annotations" && (!operation.sourceKey || !operation.targetKey)) {
    return "invalid_operation";
  }
  return null;
}

function defaultToken() {
  if (globalThis.crypto && typeof globalThis.crypto.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random()}`;
}

function header(headers, expectedName) {
  const expected = expectedName.toLowerCase();
  for (const [name, value] of Object.entries(headers)) {
    if (name.toLowerCase() === expected) return value;
  }
  return undefined;
}

function invalid(code) {
  return { status: 400, code };
}

function isPlainObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

PDF2ZHSync.SessionSecurity = SessionSecurity;
PDF2ZHSync.validateRequest = validateRequest;
PDF2ZHSync.validatePlan = validatePlan;
PDF2ZHSync.ALLOWED_OPERATION_TYPES = ALLOWED_OPERATION_TYPES;
