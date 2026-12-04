// STDIO-Eingang für den gemeinsamen Kern: Protokollkanal und Lebenszyklus (Vertrag, Abschnitte 3, 5 und 6).
// Es gibt EINEN Server je Prozess für alle Gegenstellen; keine Trennung zwischen ihnen.
import type { Readable, Writable } from "node:stream";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import type { BlenderBridgeClient } from "./bridge/client.js";
import type { AppConfig } from "./config.js";
import { ConfigError } from "./errors.js";
import type { Logger, SHUTDOWN_REASONS } from "./logger.js";
import { createMcpServer } from "./mcp-server.js";
import { createProtocolStream } from "./stdout-stream.js";
import { effectiveTools } from "./tools/register-tools.js";

/** PK5: Grenze für den gesamten Eingabepuffer. */
export const MAX_INPUT_BYTES = 4 * 1024 * 1024;
/** LZ5: Spätestens 2 s nach dem Auslöser ist der Prozess beendet; die Frist liegt mit Abstand darunter. */
export const FORCE_AFTER_MS = 1500;

export type ShutdownReason = (typeof SHUTDOWN_REASONS)[number];

export interface StdioIo {
  stdin: Readable;
  stdout: Writable;
  exit: (code: number) => void;
}

export interface RunningStdioServer {
  /** Idempotent. */
  close: (reason: ShutdownReason) => Promise<void>;
}

const EXIT_CODES: Record<ShutdownReason, number> = {
  stdin_end: 0,
  signal: 0,
  broken_pipe: 1,
  input_limit: 1,
  fatal: 1
};

const catalogError = (tool: string | undefined): ConfigError =>
  new ConfigError(
    tool ? `The tool catalog is invalid at ${tool}.` : "The tool catalog is invalid.",
    "catalog_invalid",
    "catalog",
    tool
  );

/** LZ1: Der Katalog wird geprüft, bevor der Transport verbunden und stdin gelesen wird. */
const assertCatalog = (config: AppConfig): void => {
  const seen = new Set<string>();
  for (const definition of effectiveTools(config)) {
    if (seen.has(definition.name)) {
      throw catalogError(definition.name);
    }
    seen.add(definition.name);
    try {
      z.toJSONSchema(definition.inputSchema, { io: "input", target: "draft-7" });
      z.toJSONSchema(definition.outputSchema, { io: "output", target: "draft-7" });
    } catch {
      throw catalogError(definition.name);
    }
  }
};

const processIo = (): StdioIo => {
  const protocol = createProtocolStream();
  return {
    stdin: process.stdin,
    stdout: protocol.stream,
    exit: (code) => {
      process.exitCode = code;
      const end = () => {
        if (protocol.isBlocked()) {
          // LZ5: Ein hängender Schreibvorgang hält auch process.exit fest (gemessen). Dann hilft nur das
          // harte Ende; Windows meldet dabei Exitcode 1. Erkennbar bleibt es an "forced": true im Log.
          process.kill(process.pid, "SIGKILL");
          return;
        }
        process.exit(code);
      };
      // Erst nach dem Leeren von stderr beenden, damit die letzte Logzeile ankommt.
      process.stderr.write("", end);
      setTimeout(end, 200).unref();
    }
  };
};

export const startStdioServer = async (
  config: AppConfig,
  client: BlenderBridgeClient,
  logger: Logger,
  io: StdioIo = processIo()
): Promise<RunningStdioServer> => {
  assertCatalog(config);
  let server: ReturnType<typeof createMcpServer>;
  try {
    server = createMcpServer(client, config);
  } catch (error) {
    if (error instanceof ConfigError) throw error;
    const text = error instanceof Error ? error.message : "";
    throw catalogError(effectiveTools(config).find((definition) => text.includes(definition.name))?.name);
  }
  const transport = new StdioServerTransport(io.stdin, io.stdout, { maxBufferSize: MAX_INPUT_BYTES });

  let closing: Promise<void> | undefined;
  const close = (reason: ShutdownReason): Promise<void> => {
    closing ??= new Promise<void>((resolve) => {
      const aborted = client.activeCount;
      logger.info("shutdown_started", { reason, aborted, forced: false });
      let finished = false;
      const finish = (forced: boolean) => {
        if (finished) {
          return;
        }
        finished = true;
        clearTimeout(deadline);
        logger.info("shutdown_complete", { reason, aborted, forced });
        io.exit(EXIT_CODES[reason]);
        resolve();
      };
      const deadline = setTimeout(() => finish(true), FORCE_AFTER_MS);
      const flushed = () =>
        new Promise<void>((done) => {
          if (io.stdout.destroyed || io.stdout.writableEnded || reason === "broken_pipe") {
            done();
          } else {
            io.stdout.write("", () => done());
          }
        });
      // server.close() bricht im SDK alle laufenden Handler ab; deren Abbruch erreicht die Bridge-Anfragen.
      server
        .close()
        .then(() => client.whenIdle())
        .then(flushed)
        .then(
          () => finish(false),
          () => finish(true)
        );
    });
    return closing;
  };

  // PK6, PK7: Ereignis ohne Inhalt; Meldungen von SDK und Parser werden nie ausgegeben.
  server.server.onerror = (error: Error) => {
    if (error.message.startsWith("ReadBuffer exceeded")) {
      logger.error("protocol_error", { kind: "input_limit" });
      void close("input_limit");
      return;
    }
    const invalidLine = error instanceof SyntaxError || error.name === "ZodError" || error.name === "$ZodError";
    logger.warn("protocol_error", { kind: invalidLine ? "invalid_line" : "transport" });
  };
  io.stdout.on("error", () => {
    void close("broken_pipe");
  });

  await server.connect(transport);

  // LZ4: Der SDK-Transport reagiert nicht selbst auf das Ende von stdin.
  const onInputEnd = () => {
    void close("stdin_end");
  };
  io.stdin.once("end", onInputEnd);
  io.stdin.once("close", onInputEnd);
  io.stdin.once("error", onInputEnd);

  return { close };
};
