// Real MCP server and real bridge client against an isolated HTTP mock bridge on an ephemeral port.
// Nothing here can reach a running Blender: the configuration is built from the mock's own URL.
import http from "node:http";
import type { AddressInfo } from "node:net";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { PassThrough } from "node:stream";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { CallToolResultSchema, ListToolsResultSchema } from "@modelcontextprotocol/sdk/types.js";
import { z } from "zod";
import { BlenderBridgeClient } from "../../src/bridge/client.js";
import { loadConfig, type AppConfig } from "../../src/config.js";
import { createLogger } from "../../src/logger.js";
import { createMcpServer } from "../../src/mcp-server.js";
import { MAX_INPUT_BYTES } from "../../src/stdio-server.js";
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";
import type { Args, PublishedTool, Vector } from "./data.js";

const LIVE_PORTS = new Set([3000, 8765]);

export interface BridgeRequest {
  path: string;
  operation?: string;
  args?: Args;
}
export interface MockBridge {
  url: URL;
  requests: BridgeRequest[];
  respondWith: (mode: "ok" | "bridge_error") => void;
  close: () => Promise<void>;
}

export const startMockBridge = async (): Promise<MockBridge> => {
  const requests: BridgeRequest[] = [];
  let mode: "ok" | "bridge_error" = "ok";
  const server = http.createServer((req, res) => {
    const chunks: Buffer[] = [];
    req.on("data", (chunk: Buffer) => chunks.push(chunk));
    req.on("end", () => {
      const text = Buffer.concat(chunks).toString("utf8");
      const body = (text ? JSON.parse(text) : {}) as { request_id?: string; operation?: string; args?: Args };
      // Every HTTP request is recorded, whatever its path.
      requests.push({ path: req.url ?? "", ...(body.operation ? { operation: body.operation } : {}), ...(body.args ? { args: body.args } : {}) });
      res.setHeader("content-type", "application/json");
      res.end(
        JSON.stringify(
          mode === "ok"
            ? { ok: true, request_id: body.request_id, result: body.operation === "measure"
              ? { space: "world", unit_scale: 1, decimals: 6, revisions: {}, results: [
                { id: "bounds", type: "bounds", ok: false, error: { code: "OBJECT_NOT_FOUND", message: "Mock mesh missing." } }
              ] }
              : {}, warnings: [] }
            : { ok: false, request_id: body.request_id, error: { code: "OBJECT_NOT_FOUND", message: "Mock error.", details: {} } }
        )
      );
    });
  });
  // Node closes idle keep-alive sockets after 5 s. The large boundary vectors make gaps between calls longer than that
  // under load, and a reused dead socket surfaces as BRIDGE_UNAVAILABLE. Keep idle sockets open for the whole run.
  server.keepAliveTimeout = 10 * 60 * 1000;
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address() as AddressInfo;
  if (LIVE_PORTS.has(port)) throw new Error(`Refusing to run on live port ${port}.`);
  return {
    url: new URL(`http://127.0.0.1:${port}`),
    requests,
    respondWith: (next) => {
      mode = next;
    },
    close: () => new Promise<void>((resolve, reject) => server.close((e) => (e ? reject(e) : resolve())))
  };
};

export const mockConfig = (bridge: MockBridge): AppConfig => {
  const config = loadConfig({ BLENDER_BRIDGE_TOKEN: "contract-token", BLENDER_BRIDGE_URL: bridge.url.href, BLENDER_PREVIEW_UI: "off" });
  if (config.blenderBridgeUrl.port !== bridge.url.port) throw new Error("Configuration does not point at the mock bridge.");
  return config;
};

export const mockClient = (bridge: MockBridge): BlenderBridgeClient =>
  new BlenderBridgeClient({
    bridgeUrl: bridge.url,
    token: "contract-token",
    commandTimeoutMs: 30000,
    renderTimeoutMs: 30000,
    logger: { debug: () => {}, info: () => {}, warn: () => {}, error: () => {} }
  });

export const silentLogger = () => createLogger("error");

export interface Observation {
  reached: boolean;
  requestCount: number;
  operation?: string | undefined;
  wire?: Args | undefined;
  isError: boolean;
  hasStructuredContent: boolean;
  structuredContent?: Record<string, unknown> | undefined;
  text: string;
}

interface SafeParser {
  safeParseAsync: (value: unknown) => Promise<{ success: boolean; data?: unknown }>;
}

/** The one McpServer method the harness observes, typed independently of the SDK's overloads. */
interface Registrar {
  registerTool: (this: unknown, name: string, config: { inputSchema?: unknown }, handler: unknown) => unknown;
}

export interface Session {
  tools: PublishedTool[];
  /** Input schemas exactly as handed to McpServer.registerTool (a public API). */
  registered: Map<string, SafeParser>;
  runtimeSchemas: Record<string, unknown>;
  call: (tool: string, args: Args) => Promise<Observation>;
  bridge: MockBridge;
  close: () => Promise<void>;
}

export const openSession = async (): Promise<Session> => {
  const bridge = await startMockBridge();
  const registered = new Map<string, SafeParser>();
  const prototype = McpServer.prototype as unknown as Registrar;
  const original = prototype.registerTool;
  prototype.registerTool = function (this: unknown, name, config, handler) {
    // This historical harness covers operations dispatched to the Blender bridge.
    if (name !== "blender_list_skills" && name !== "blender_get_skill") {
      registered.set(name.replace(/^blender_/, ""), config.inputSchema as SafeParser);
    }
    return original.call(this, name, config, handler);
  };
  let mcp: ReturnType<typeof createMcpServer>;
  try {
    mcp = createMcpServer(mockClient(bridge), mockConfig(bridge));
  } finally {
    prototype.registerTool = original;
  }
  const client = new Client({ name: "contract", version: "1" });
  const input = new PassThrough();
  const output = new PassThrough();
  const server = mcp.prepareStdio(input, output, MAX_INPUT_BYTES);
  await server.connect();
  await client.connect(new StdioServerTransport(output, input, { maxBufferSize: MAX_INPUT_BYTES }));
  const listed = await client.request({ method: "tools/list", params: {} }, ListToolsResultSchema);

  return {
    tools: listed.tools.filter(({ name }) => name !== "blender_list_skills" && name !== "blender_get_skill") as unknown as PublishedTool[],
    registered,
    runtimeSchemas: Object.fromEntries(
      TOOL_DEFINITIONS.map((d) => [d.operation, z.toJSONSchema(d.inputSchema, { io: "input", target: "draft-7" })])
    ),
    bridge,
    call: async (tool, args) => {
      const before = bridge.requests.length;
      // Raw request: client-side output validation must not blur whether the input was accepted.
      const result = await client.request({ method: "tools/call", params: { name: `blender_${tool}`, arguments: args } }, CallToolResultSchema);
      const seen = bridge.requests.slice(before);
      const first = result.content[0];
      return {
        reached: seen.length > 0,
        requestCount: seen.length,
        operation: seen[0]?.operation,
        wire: seen[0]?.args,
        isError: result.isError === true,
        hasStructuredContent: result.structuredContent !== undefined,
        structuredContent: result.structuredContent,
        text: first?.type === "text" ? first.text : ""
      };
    },
    close: async () => {
      await client.close();
      await server.close();
      await bridge.close();
    }
  };
};

export const observeAll = async (session: Session, vectors: Vector[]): Promise<Map<string, Observation>> => {
  const out = new Map<string, Observation>();
  for (const vector of vectors) out.set(vector.id, await session.call(vector.tool, vector.args));
  return out;
};
