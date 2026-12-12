import { randomUUID } from "node:crypto";
import { operationNames, PROTOCOL_VERSION } from "./bridge/protocol.js";
import { CONFIG_REASONS, CONFIG_SETTINGS, ERROR_CODES } from "./errors.js";

export type LogLevel = "debug" | "info" | "warn" | "error";

const LEVEL_ORDER: Record<LogLevel, number> = {
  debug: 10,
  info: 20,
  warn: 30,
  error: 40
};

const SECRET_KEY_PATTERN = /token|authorization|secret|password|api[_-]?key/i;
const BASE64ISH_PATTERN = /^[A-Za-z0-9+/=_-]{256,}$/;

export type LogFields = Record<string, unknown>;

export interface Logger {
  debug(message: string, fields?: LogFields): void;
  info(message: string, fields?: LogFields): void;
  warn(message: string, fields?: LogFields): void;
  error(message: string, fields?: LogFields): void;
}

export const redactForLog = (value: unknown): unknown => {
  if (value === null || value === undefined) {
    return value;
  }
  if (typeof value === "string") {
    if (BASE64ISH_PATTERN.test(value)) {
      return "[redacted-large-string]";
    }
    return value.replace(/Bearer\s+[A-Za-z0-9._~+/=-]+/g, "Bearer [redacted]");
  }
  if (typeof value !== "object") {
    return value;
  }
  if (Array.isArray(value)) {
    return value.slice(0, 50).map((item) => redactForLog(item));
  }

  const input = value as Record<string, unknown>;
  const output: Record<string, unknown> = {};
  for (const [key, item] of Object.entries(input)) {
    output[key] = SECRET_KEY_PATTERN.test(key) ? "[redacted]" : redactForLog(item);
  }
  return output;
};

type Check = (value: unknown) => boolean;

const oneOf =
  (values: readonly string[]): Check =>
  (value) =>
    typeof value === "string" && values.includes(value);
const matches =
  (pattern: RegExp): Check =>
  (value) =>
    typeof value === "string" && pattern.test(value);
const count: Check = (value) => typeof value === "number" && Number.isInteger(value) && value >= 0;
const bool: Check = (value) => typeof value === "boolean";

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const source = oneOf(["default", "env", "file"]);

export const SHUTDOWN_REASONS = ["stdin_end", "signal", "broken_pipe", "input_limit", "fatal"] as const;
export const OUTCOMES = ["ok", "bridge_error", "timeout", "cancelled", "unavailable"] as const;
export const FATAL_ERROR_CLASSES = [
  "Error",
  "TypeError",
  "RangeError",
  "SyntaxError",
  "ReferenceError",
  "EvalError",
  "URIError",
  "AggregateError",
  "other"
] as const;
export const FATAL_CODES = ["uncaught_exception", "unhandled_rejection", "startup"] as const;

const shutdownFields = { reason: oneOf(SHUTDOWN_REASONS), aborted: count, forced: bool };

const skillFields = {
  name: matches(/^[a-z][a-z0-9-]{2,63}$/), version: matches(/^[0-9A-Za-z][0-9A-Za-z._+-]{0,31}$/),
  package_sha256: matches(/^[a-f0-9]{64}$/), status: oneOf(["ready", "unavailable", "blocked"]),
  reason: matches(/^[a-z0-9_:,-]{1,2048}$/), outcome: oneOf(["ok", "error"]),
  error_code: matches(/^(?:VALIDATION_ERROR|SKILL_[A-Z_]{1,32})$/)
};

/** Erlaubnisliste für stderr: Ereignis -> Feld -> Prüfung. Alles andere wird verworfen, nicht bereinigt. */
export const LOG_ALLOWLIST: Record<string, Record<string, Check>> = {
  startup: {
    version: matches(/^\d+\.\d+\.\d+[0-9A-Za-z.+-]{0,32}$/),
    node: matches(/^v\d+\.\d+\.\d+[0-9A-Za-z.+-]{0,32}$/),
    pid: count,
    protocol_version: oneOf([String(PROTOCOL_VERSION)])
  },
  config_loaded: {
    preview_ui_source: source,
    token_source: source,
    bridge_url_source: source,
    command_timeout_source: source,
    render_timeout_source: source,
    log_level_source: source
  },
  config_refused: {
    reason: oneOf(CONFIG_REASONS),
    setting: oneOf(CONFIG_SETTINGS),
    tool: matches(/^blender_[a-z0-9_]{1,64}$/)
  },
  bridge_command: {
    request_id: matches(UUID_PATTERN),
    operation: oneOf(operationNames),
    duration_ms: count,
    success: bool,
    outcome: oneOf(OUTCOMES),
    error_code: oneOf(ERROR_CODES)
  },
  skill_get: { ...skillFields, path: matches(/^(?:SKILL\.md|references\/[a-z0-9_-]{1,64}\.md)$/) },
  skill_list: skillFields,
  skill_catalog: skillFields,
  skill_unlisted: skillFields,
  protocol_error: { kind: oneOf(["invalid_line", "input_limit", "transport"]) },
  shutdown_started: shutdownFields,
  shutdown_complete: shutdownFields,
  fatal: { error_class: oneOf(FATAL_ERROR_CLASSES), code: oneOf(FATAL_CODES) }
};

const INSTANCE_ID = randomUUID();

export const formatLogLine = (level: LogLevel, event: string, fields: LogFields = {}): string | undefined => {
  if (!Object.hasOwn(LOG_ALLOWLIST, event)) {
    return undefined;
  }
  const allowed = LOG_ALLOWLIST[event]!;
  const payload: Record<string, unknown> = {
    timestamp: new Date().toISOString(),
    level,
    event,
    instance: INSTANCE_ID
  };
  for (const [key, check] of Object.entries(allowed)) {
    if (Object.hasOwn(fields, key) && check(fields[key])) {
      payload[key] = fields[key];
    }
  }
  return JSON.stringify(payload);
};

/** Schreibt ausschließlich auf stderr (PK2); stdout gehört dem MCP-Protokoll. */
export const createLogger = (
  level: LogLevel = "info",
  write: (line: string) => void = (line) => {
    process.stderr.write(`${line}\n`);
  }
): Logger => {
  const threshold = LEVEL_ORDER[level] ?? LEVEL_ORDER.info;

  const emit = (entryLevel: LogLevel, event: string, fields?: LogFields) => {
    if (LEVEL_ORDER[entryLevel] < threshold) {
      return;
    }
    const line = formatLogLine(entryLevel, event, fields);
    if (line !== undefined) {
      write(line);
    }
  };

  return {
    debug: (event, fields) => emit("debug", event, fields),
    info: (event, fields) => emit("info", event, fields),
    warn: (event, fields) => emit("warn", event, fields),
    error: (event, fields) => emit("error", event, fields)
  };
};
