// Invalid input must not produce ANY HTTP request to the bridge. Real server, real bridge client,
// isolated mock bridge. Must already pass on the baseline and must stay green.
import http from "node:http";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { startHttpServer, type RunningHttpServer } from "../../src/transport.js";
import { loadVectors } from "./data.js";
import {
  mockClient, mockConfig, openSession, silentLogger, startMockBridge, type MockBridge, type Session
} from "./harness.js";

const vectors = loadVectors();
const invalid = vectors.filter((v) => v.expect === "reject");
const oneValidPerTool = [...new Map(vectors.filter((v) => v.kind === "positive").map((v) => [v.tool, v])).values()];

describe("bridge isolation, in-memory MCP transport", () => {
  let session: Session;
  beforeAll(async () => {
    session = await openSession();
  });
  afterAll(async () => {
    await session.close();
  });

  it("points at an ephemeral mock, not at a live service", () => {
    expect(["3000", "8765"]).not.toContain(session.bridge.url.port);
    expect(session.bridge.url.hostname).toBe("127.0.0.1");
  });

  it("positive control: a valid call per tool produces exactly one bridge request", async () => {
    expect(oneValidPerTool).toHaveLength(38);
    for (const vector of oneValidPerTool) {
      const seen = await session.call(vector.tool, vector.args);
      expect([vector.id, seen.requestCount, seen.operation]).toEqual([vector.id, 1, vector.tool]);
    }
  });

  it("no invalid vector produces any request", async () => {
    expect(invalid.length).toBeGreaterThan(900);
    const before = session.bridge.requests.length;
    const leaked: string[] = [];
    for (const vector of invalid) if ((await session.call(vector.tool, vector.args)).reached) leaked.push(vector.id);
    expect(leaked).toEqual([]);
    expect(session.bridge.requests.length).toBe(before);
  }, 180000);

  it("documents the actual error contract: SDK input errors are text only", async () => {
    const seen = await session.call("get_object", {});
    expect(seen).toMatchObject({ isError: true, hasStructuredContent: false, reached: false });
    expect(seen.text).toMatch(/^MCP error -32602: Input validation error: Invalid arguments for tool blender_get_object/);
  });

  it("documents the actual error contract: bridge errors carry structuredContent", async () => {
    session.bridge.respondWith("bridge_error");
    try {
      const seen = await session.call("get_object", { name: "A" });
      expect(seen).toMatchObject({ isError: true, hasStructuredContent: true, reached: true });
      expect(seen.text).toBe("OBJECT_NOT_FOUND: Mock error.");
    } finally {
      session.bridge.respondWith("ok");
    }
  });
});

describe("bridge isolation, real HTTP transport", () => {
  let bridge: MockBridge;
  let running: RunningHttpServer;

  beforeAll(async () => {
    bridge = await startMockBridge();
    running = await startHttpServer({ ...mockConfig(bridge), mcpPort: 0 }, mockClient(bridge), silentLogger());
  });
  afterAll(async () => {
    await running.close();
    await bridge.close();
  });

  const post = (tool: string, args: unknown): Promise<number> =>
    new Promise((resolve, reject) => {
      const body = JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: `blender_${tool}`, arguments: args } });
      const request = http.request(
        running.url,
        { method: "POST", agent: false, headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream", "Content-Length": Buffer.byteLength(body) } },
        (response) => {
          response.resume();
          response.on("end", () => resolve(response.statusCode ?? 0));
        }
      );
      request.on("error", reject);
      request.end(body);
    });

  it("positive control over HTTP", async () => {
    const before = bridge.requests.length;
    expect(await post("get_object", { name: "A" })).toBe(200);
    expect(bridge.requests.length).toBe(before + 1);
  });

  it("no invalid vector below the HTTP body limit produces any request over HTTP", async () => {
    // Larger bodies are refused by the transport itself (1 MB limit) before any tool code runs.
    const sized = invalid.filter((v) => Buffer.byteLength(JSON.stringify(v.args)) < 900_000);
    expect(sized.length).toBeGreaterThan(900);
    const before = bridge.requests.length;
    for (const vector of sized) expect([vector.id, await post(vector.tool, vector.args)]).toEqual([vector.id, 200]);
    expect(bridge.requests.length).toBe(before);
  }, 180000);
});
