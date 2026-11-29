#!/usr/bin/env node
// Regulärer MCP-Zugang über STDIO: Konfiguration -> Logger -> Bridge-Client -> startStdioServer.
// Auf stdout steht nur das MCP-Protokoll; alle eigenen Meldungen gehen nach stderr.
import { BlenderBridgeClient } from "./bridge/client.js";
import { PROTOCOL_VERSION } from "./bridge/protocol.js";
import { resolveEntryConfig, scrubEnvironment } from "./entry-config.js";
import { ConfigError } from "./errors.js";
import { createLogger, FATAL_ERROR_CLASSES, type LogLevel } from "./logger.js";
import { getPackageVersion } from "./package-info.js";
import { startStdioServer, type RunningStdioServer } from "./stdio-server.js";

const requestedLevel = (value: string | undefined): LogLevel =>
  value === "debug" || value === "warn" || value === "error" ? value : "info";

const exitAfterFlush = (code: number): void => {
  process.exitCode = code;
  process.stderr.write("", () => process.exit(code));
  setTimeout(() => process.exit(code), 200).unref();
};

const main = async (): Promise<void> => {
  scrubEnvironment(process.env);
  const logger = createLogger(requestedLevel(process.env.LOG_LEVEL));
  let running: RunningStdioServer | undefined;

  // PK4: festes Ereignis mit Fehlerklasse und Code, ohne Meldung und Stack.
  const fatal = (code: "uncaught_exception" | "unhandled_rejection" | "startup", error: unknown): void => {
    const name = error instanceof Error ? error.constructor.name : "other";
    const errorClass = (FATAL_ERROR_CLASSES as readonly string[]).includes(name) ? name : "other";
    logger.error("fatal", { error_class: errorClass, code });
    if (running) {
      void running.close("fatal");
    } else {
      exitAfterFlush(1);
    }
  };
  process.on("uncaughtException", (error) => fatal("uncaught_exception", error));
  process.on("unhandledRejection", (reason) => fatal("unhandled_rejection", reason));

  logger.info("startup", {
    version: getPackageVersion(),
    node: process.version,
    pid: process.pid,
    protocol_version: String(PROTOCOL_VERSION)
  });

  try {
    const { config, sources } = await resolveEntryConfig(process.env);
    logger.info("config_loaded", { ...sources });
    const client = new BlenderBridgeClient({
      bridgeUrl: config.blenderBridgeUrl,
      token: config.blenderBridgeToken,
      commandTimeoutMs: config.commandTimeoutMs,
      renderTimeoutMs: config.renderTimeoutMs,
      logger
    });
    running = await startStdioServer(config, client, logger);
    for (const signal of ["SIGINT", "SIGTERM", "SIGBREAK"] as const) {
      process.on(signal, () => {
        void running?.close("signal");
      });
    }
  } catch (error) {
    // KF11: genau ein config_refused, Exit 1, kein Byte auf stdout.
    if (error instanceof ConfigError) {
      logger.error("config_refused", {
        reason: error.reason,
        setting: error.setting,
        ...(error.tool ? { tool: error.tool } : {})
      });
      exitAfterFlush(1);
      return;
    }
    fatal("startup", error);
  }
};

void main();
