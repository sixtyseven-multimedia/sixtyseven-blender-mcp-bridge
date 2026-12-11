import { randomUUID } from "node:crypto";
import { BridgeError, normalizeErrorCode } from "../errors.js";
import type { Logger } from "../logger.js";
import {
  bridgeHealthSchema,
  bridgeResponseSchema,
  bridgeStatusSchema,
  MAX_BRIDGE_RESPONSE_BYTES,
  PROTOCOL_VERSION,
  type BridgeHealth,
  type BridgeOperation,
  type BridgeStatus
} from "./protocol.js";

export interface BridgeClientOptions {
  bridgeUrl: URL;
  token: string;
  commandTimeoutMs: number;
  renderTimeoutMs: number;
  logger: Logger;
  maxResponseBytes?: number;
  userAgent?: string;
}

export interface BridgeCallOptions {
  readOnly: boolean;
  timeoutMs?: number;
  /** Abbruch durch die Gegenstelle oder das Herunterfahren. Nach dem Senden ist das Ergebnis unbekannt (AB6). */
  signal?: AbortSignal;
}

export interface BridgeCommandResult {
  requestId: string;
  result: unknown;
  warnings: string[];
}

export class BlenderBridgeClient {
  private readonly bridgeUrl: URL;
  private readonly token: string;
  private readonly commandTimeoutMs: number;
  private readonly renderTimeoutMs: number;
  private readonly logger: Logger;
  private readonly maxResponseBytes: number;
  private readonly userAgent: string;
  private readonly active = new Set<Promise<unknown>>();

  constructor(options: BridgeClientOptions) {
    this.bridgeUrl = options.bridgeUrl;
    this.token = options.token;
    this.commandTimeoutMs = options.commandTimeoutMs;
    this.renderTimeoutMs = options.renderTimeoutMs;
    this.logger = options.logger;
    this.maxResponseBytes = options.maxResponseBytes ?? MAX_BRIDGE_RESPONSE_BYTES;
    this.userAgent = options.userAgent ?? "blender-chatgpt-mcp/0.1.0";
  }

  async health(): Promise<BridgeHealth> {
    const url = new URL("/healthz", this.bridgeUrl);
    const response = await fetch(url, {
      method: "GET",
      headers: { "User-Agent": this.userAgent },
      redirect: "error"
    });
    const json = await this.readJson(response, 128 * 1024);
    return bridgeHealthSchema.parse(json);
  }

  async status(): Promise<BridgeStatus> {
    const url = new URL("/v1/status", this.bridgeUrl);
    const response = await fetch(url, {
      method: "GET",
      headers: this.authHeaders(),
      redirect: "error"
    });
    if (response.status === 401) {
      throw new BridgeError({ code: "AUTH_INVALID", message: "Blender bridge authentication failed.", status: 401 });
    }
    const json = await this.readJson(response, this.maxResponseBytes);
    return bridgeStatusSchema.parse(json);
  }

  /** Zahl der laufenden Befehle. */
  get activeCount(): number {
    return this.active.size;
  }

  /** Erfüllt, sobald kein Befehl mehr läuft. */
  async whenIdle(): Promise<void> {
    while (this.active.size > 0) {
      await Promise.allSettled([...this.active]);
    }
  }

  call(operation: BridgeOperation, args: unknown, options: BridgeCallOptions): Promise<BridgeCommandResult> {
    const task = this.perform(operation, args, options);
    this.active.add(task);
    const done = () => {
      this.active.delete(task);
    };
    task.then(done, done);
    return task;
  }

  private async perform(
    operation: BridgeOperation,
    args: unknown,
    options: BridgeCallOptions
  ): Promise<BridgeCommandResult> {
    const requestId = randomUUID();
    const timeoutMs = options.timeoutMs ?? this.defaultTimeout(operation);
    const external = options.signal;
    const isCancelled = (): boolean => external?.aborted === true;
    const attempt = async (): Promise<BridgeCommandResult> => {
      const started = Date.now();
      const log = (outcome: string, errorCode?: string) => {
        const fields = {
          request_id: requestId,
          operation,
          duration_ms: Date.now() - started,
          success: outcome === "ok",
          outcome,
          ...(errorCode ? { error_code: errorCode } : {})
        };
        if (outcome === "ok") {
          this.logger.info("bridge_command", fields);
        } else {
          this.logger.warn("bridge_command", fields);
        }
      };
      // AB5: Die sichtbaren Codes und Texte bleiben wie bisher; unterschieden wird nur intern und im Log.
      const abortedError = () =>
        new BridgeError({ code: "COMMAND_TIMEOUT", message: "Blender bridge command timed out.", details: { execution_state: "unknown" }, requestId });
      if (isCancelled()) {
        log("cancelled");
        throw abortedError();
      }
      const controller = new AbortController();
      let timedOut = false;
      const timeout = setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, timeoutMs);
      const cancel = () => controller.abort();
      external?.addEventListener("abort", cancel, { once: true });
      try {
        const url = new URL("/v1/commands", this.bridgeUrl);
        const response = await fetch(url, {
          method: "POST",
          headers: {
            ...this.authHeaders(),
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            request_id: requestId,
            protocol_version: PROTOCOL_VERSION,
            client_timeout_ms: timeoutMs,
            operation,
            args
          }),
          redirect: "error",
          signal: controller.signal
        });
        const payload = bridgeResponseSchema.parse(await this.readJson(response, this.maxResponseBytes));
        if (payload.request_id && payload.request_id !== requestId) {
          throw new BridgeError({
            code: "REQUEST_ID_MISMATCH",
            message: "Blender bridge returned a mismatched request ID.",
            status: response.status,
            requestId
          });
        }
        if (!payload.ok) {
          throw new BridgeError({
            code: normalizeErrorCode(payload.error.code),
            message: payload.error.message,
            status: response.status,
            details: payload.error.details,
            requestId
          });
        }
        if (operation === "get_status" && typeof payload.result === "object" && payload.result !== null &&
            "protocol_version" in payload.result && payload.result.protocol_version !== PROTOCOL_VERSION) {
          throw new BridgeError({
            code: "PROTOCOL_VERSION_MISMATCH",
            message: "Restart with a server and add-on using protocol 1.3.0.",
            details: { expected: PROTOCOL_VERSION },
            requestId
          });
        }
        log("ok");
        return {
          requestId,
          result: payload.result,
          warnings: payload.warnings
        };
      } catch (error) {
        if (isCancelled()) {
          log("cancelled");
          throw abortedError();
        }
        if (error instanceof BridgeError) {
          log("bridge_error", error.code);
          throw error;
        }
        const code =
          timedOut || (error instanceof DOMException && error.name === "AbortError")
            ? "COMMAND_TIMEOUT"
            : "BRIDGE_UNAVAILABLE";
        log(code === "COMMAND_TIMEOUT" ? "timeout" : "unavailable", code);
        throw new BridgeError({
          code,
          message: code === "COMMAND_TIMEOUT" ? "Blender bridge command timed out." : "Blender bridge is unavailable.",
          ...(code === "COMMAND_TIMEOUT" ? { details: { execution_state: "unknown" } } : {}),
          requestId
        });
      } finally {
        clearTimeout(timeout);
        external?.removeEventListener("abort", cancel);
      }
    };

    try {
      return await attempt();
    } catch (error) {
      // AB3: Nach einem Abbruch wird nie wiederholt, auch nicht bei lesenden Aufrufen.
      if (options.readOnly && !isCancelled() && error instanceof BridgeError && error.code === "BRIDGE_UNAVAILABLE") {
        return attempt();
      }
      throw error;
    }
  }

  authHeaders(): Record<string, string> {
    return {
      Authorization: `Bearer ${this.token}`,
      "User-Agent": this.userAgent
    };
  }

  private defaultTimeout(operation: BridgeOperation): number {
    return operation === "render_preview" ? this.renderTimeoutMs : this.commandTimeoutMs;
  }

  private async readJson(response: Response, maxBytes: number): Promise<unknown> {
    const contentLength = response.headers.get("content-length");
    if (contentLength && Number(contentLength) > maxBytes) {
      throw new BridgeError({
        code: "RESPONSE_TOO_LARGE",
        message: "Blender bridge response exceeded the configured size limit.",
        status: response.status
      });
    }
    const text = await response.text();
    if (Buffer.byteLength(text, "utf8") > maxBytes) {
      throw new BridgeError({
        code: "RESPONSE_TOO_LARGE",
        message: "Blender bridge response exceeded the configured size limit.",
        status: response.status
      });
    }
    try {
      return JSON.parse(text) as unknown;
    } catch {
      throw new BridgeError({
        code: "INVALID_JSON",
        message: "Blender bridge returned invalid JSON.",
        status: response.status
      });
    }
  }
}
