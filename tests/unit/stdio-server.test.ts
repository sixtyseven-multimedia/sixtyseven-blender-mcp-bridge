// Prüfungen auf Aufrufebene: T10 (stdin nie gelesen), T13, T16, T21 (Quelltext), T25 (kein listen).
import { readdirSync, readFileSync } from "node:fs";
import net from "node:net";
import { fileURLToPath } from "node:url";
import { PassThrough } from "node:stream";
import { afterEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { BlenderBridgeClient } from "../../src/bridge/client.js";
import { loadConfig } from "../../src/config.js";
import { createLogger, type Logger } from "../../src/logger.js";
import { startStdioServer } from "../../src/stdio-server.js";
import { makeToolHandler } from "../../src/tools/common.js";
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";

const config = loadConfig({ BLENDER_BRIDGE_TOKEN: "x".repeat(43), BLENDER_BRIDGE_URL: "http://127.0.0.1:9", BLENDER_PREVIEW_UI: "off" });

const recording = () => {
  const lines: Record<string, unknown>[] = [];
  const logger: Logger = createLogger("info", (line) => lines.push(JSON.parse(line) as Record<string, unknown>));
  return { lines, logger };
};

const makeClient = (logger: Logger) =>
  new BlenderBridgeClient({ bridgeUrl: config.blenderBridgeUrl, token: config.blenderBridgeToken, commandTimeoutMs: 30000, renderTimeoutMs: 30000, logger });

const streams = () => {
  const stdin = new PassThrough();
  const stdout = new PassThrough();
  let written = 0;
  stdout.on("data", (chunk: Buffer) => {
    written += chunk.length;
  });
  return { stdin, stdout, written: () => written };
};

/** Fetch, das erst bei Abbruch endet. */
const hangingFetch = () =>
  vi.fn(
    (_url: string | URL | Request, init?: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      })
  );

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("stdio server on injected streams", () => {
  it("T10 refuses an invalid tool catalog before reading stdin or writing stdout", async () => {
    const io = streams();
    const { logger } = recording();
    const original = TOOL_DEFINITIONS[0]!.inputSchema;
    TOOL_DEFINITIONS[0]!.inputSchema = z.object({ when: z.date() });
    const stdinListeners = io.stdin.listenerCount("data");
    try {
      await expect(startStdioServer(config, makeClient(logger), logger, { ...io, exit: () => {} })).rejects.toThrow(
        TOOL_DEFINITIONS[0]!.name
      );
    } finally {
      TOOL_DEFINITIONS[0]!.inputSchema = original;
    }
    expect(io.stdin.listenerCount("data")).toBe(stdinListeners);
    expect(io.written()).toBe(0);
  });

  it("T13 close(signal) aborts a hanging request and exits 0", async () => {
    const io = streams();
    const { logger, lines } = recording();
    const fetchMock = hangingFetch();
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient(logger);
    const exit = vi.fn();
    const running = await startStdioServer(config, client, logger, { ...io, exit });
    const send = (message: unknown) => io.stdin.write(`${JSON.stringify(message)}\n`);
    send({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-11-25", capabilities: {}, clientInfo: { name: "t", version: "1" } } });
    send({ jsonrpc: "2.0", id: 2, method: "tools/call", params: { name: "blender_create_primitive", arguments: { primitive_type: "cube", name: "A" } } });
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    await running.close("signal");
    await running.close("signal");
    expect(fetchMock.mock.calls[0]![1]!.signal!.aborted).toBe(true);
    const names = lines.map((l) => (l.event === "bridge_command" ? `command:${String(l.outcome)}` : String(l.event)));
    expect(names.indexOf("command:cancelled")).toBeGreaterThanOrEqual(0);
    expect(names.indexOf("command:cancelled")).toBeLessThan(names.indexOf("shutdown_complete"));
    expect(lines.filter((l) => l.event === "shutdown_complete")).toEqual([
      expect.objectContaining({ reason: "signal", forced: false })
    ]);
    expect(exit).toHaveBeenCalledTimes(1);
    expect(exit).toHaveBeenCalledWith(0);
  });

  it("T16 does not retry a read call after the handler signal fired", async () => {
    const controller = new AbortController();
    const fetchMock = vi.fn(() => {
      controller.abort();
      return Promise.reject(new TypeError("connect failed"));
    });
    vi.stubGlobal("fetch", fetchMock);
    const definition = TOOL_DEFINITIONS.find((tool) => tool.name === "blender_get_status")!;
    const { logger, lines } = recording();
    await makeToolHandler(definition, makeClient(logger), { commandTimeoutMs: 1000, renderTimeoutMs: 1000 })(
      {},
      { signal: controller.signal }
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(lines.map((l) => l.outcome)).toEqual(["cancelled"]);
  });

  it("T21 uses no session or client capability state in the sources", () => {
    const root = fileURLToPath(new URL("../../src/", import.meta.url));
    const files = (readdirSync(root, { recursive: true }) as string[]).filter((f) => f.endsWith(".ts"));
    expect(files.length).toBeGreaterThan(10);
    const hits = files
      .filter((f) => /getClientCapabilities|getClientVersion|oninitialized|sessionId|clientInfo/.test(readFileSync(root + f, "utf8")));
    expect(hits).toEqual([]);
  });

  it("T25 never calls listen() while serving", async () => {
    const listen = vi.spyOn(net.Server.prototype, "listen");
    const control = net.createServer().listen(0, "127.0.0.1");
    expect(listen).toHaveBeenCalledTimes(1);
    control.close();
    listen.mockClear();
    const io = streams();
    const { logger } = recording();
    const running = await startStdioServer(config, makeClient(logger), logger, { ...io, exit: () => {} });
    io.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list", params: {} })}\n`);
    await vi.waitFor(() => expect(io.written()).toBeGreaterThan(0));
    await running.close("stdin_end");
    expect(listen).not.toHaveBeenCalled();
    listen.mockRestore();
  });
});

describe("tool input diagnostics", () => {
  const definition = TOOL_DEFINITIONS.find(tool => tool.name === "blender_measure")!;
  const client = makeClient(recording().logger);
  const handler = makeToolHandler(definition, client, { commandTimeoutMs: 1000, renderTimeoutMs: 1000 });

  it.each([
    [{ id: "q", type: "raycas" }, { path: ["queries", 0, "type"], allowed: ["bounds", "distance", "raycast", "closest_point", "intersects", "element_stats"], closest: "raycast" }],
    [{ id: "q", type: "bounds", targets: ["Cube"], geometry: "xxxxxxxx" }, { path: ["queries", 0, "geometry"], allowed: ["evaluated", "base"] }],
    [{ id: "q", type: "intersects", a: "A", b: "B", tolerance: 1 }, { path: ["queries", 0, "tolerance"], bounds: { max: 0.1 } }]
  ])("returns an optional corrective hint for %j", async (query, expected) => {
    const reply = await handler({ queries: [query] });
    expect(reply).toMatchObject({
      isError: true,
      structuredContent: { ok: false, error: {
        code: "VALIDATION_ERROR",
        details: { issues: [expected] }
      } }
    });
    if ("allowed" in expected && !("closest" in expected)) {
      expect(JSON.stringify(reply)).not.toContain('"closest"');
    }
    expect(JSON.stringify(reply)).not.toContain("xxxxxxxx");
  });
});
