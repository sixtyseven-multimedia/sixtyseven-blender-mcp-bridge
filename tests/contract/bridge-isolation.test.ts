// Invalid input must not produce ANY HTTP request to the bridge. Real server, real bridge client,
// isolated mock bridge. Must already pass on the baseline and must stay green.
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { fileURLToPath } from "node:url";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { MAX_INPUT_BYTES } from "../../src/stdio-server.js";
import { loadInventory, loadVectors } from "./data.js";
import { openSession, startMockBridge, type MockBridge, type Session } from "./harness.js";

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
    // One positive per inventoried tool: the count follows the reference data instead of a frozen literal.
    expect(oneValidPerTool).toHaveLength(Object.keys(loadInventory().tools).length);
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

  it("returns geometry diagnostics without reaching Blender", async () => {
    const seen = await session.call("measure", { queries: [{ id: "q", type: "raycas" }] });
    expect(seen).toMatchObject({ isError: true, hasStructuredContent: true, reached: false });
    expect(seen.structuredContent).toMatchObject({ error: {
      code: "VALIDATION_ERROR", details: { issues: [{ path: ["queries", 0, "type"], closest: "raycast" }] }
    } });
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

// The built STDIO entry as a child process with real pipes against the same mock bridge. Needs `npm run build`.
const ENTRY = fileURLToPath(new URL("../../dist/stdio.js", import.meta.url));
// The entry checks the token form (contract KF4); this value is fantasy and only the mock bridge ever sees it.
const FANTASY_TOKEN = "FANTASIE_contract_token_0123456789_abcdefghijklmnop";
const REPLY_CEILING_MS = 15000;

interface Reply {
  id?: number | string;
  result?: unknown;
  error?: unknown;
}

describe("bridge isolation, real STDIO transport", () => {
  let bridge: MockBridge;
  let child: ChildProcessWithoutNullStreams;
  const replies: Reply[] = [];
  const foreignLines: string[] = [];
  let buffered = "";
  let nextId = 1;

  const send = (message: unknown) => child.stdin.write(`${JSON.stringify(message)}\n`);
  const replyTo = async (id: number): Promise<Reply> => {
    const deadline = Date.now() + REPLY_CEILING_MS;
    while (Date.now() < deadline) {
      const found = replies.find((r) => r.id === id);
      if (found) return found;
      if (child.exitCode !== null) throw new Error(`server ended with ${child.exitCode} before replying to ${id}`);
      await new Promise((resolve) => setTimeout(resolve, 2));
    }
    throw new Error(`no reply to ${id} within ${REPLY_CEILING_MS} ms (test infrastructure limit)`);
  };
  const callMessage = (id: number, tool: string, args: unknown) => ({
    jsonrpc: "2.0", id, method: "tools/call", params: { name: `blender_${tool}`, arguments: args }
  });

  beforeAll(async () => {
    bridge = await startMockBridge();
    const env: Record<string, string> = { BLENDER_BRIDGE_TOKEN: FANTASY_TOKEN, BLENDER_BRIDGE_URL: bridge.url.href };
    for (const name of ["SystemRoot", "PATH", "TEMP", "TMP", "HOME"]) {
      const value = process.env[name];
      if (value !== undefined) env[name] = value;
    }
    child = spawn(process.execPath, [ENTRY], { env, stdio: ["pipe", "pipe", "pipe"], windowsHide: true });
    child.stderr.resume();
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", (chunk: string) => {
      buffered += chunk;
      for (let end = buffered.indexOf("\n"); end >= 0; end = buffered.indexOf("\n")) {
        const line = buffered.slice(0, end);
        buffered = buffered.slice(end + 1);
        try {
          replies.push(JSON.parse(line) as Reply);
        } catch {
          foreignLines.push(line);
        }
      }
    });
    const id = nextId++;
    send({ jsonrpc: "2.0", id, method: "initialize", params: { protocolVersion: "2025-11-25", capabilities: {}, clientInfo: { name: "contract", version: "1" } } });
    expect((await replyTo(id)).result).toBeDefined();
    send({ jsonrpc: "2.0", method: "notifications/initialized" });
  });
  afterAll(async () => {
    const ended = new Promise((resolve) => child.once("exit", resolve));
    child.stdin.end();
    const timer = setTimeout(() => child.kill(), 5000);
    if (child.exitCode === null) await ended;
    clearTimeout(timer);
    await bridge.close();
  });

  it("positive control over STDIO", async () => {
    const before = bridge.requests.length;
    const id = nextId++;
    send(callMessage(id, "get_object", { name: "A" }));
    expect((await replyTo(id)).result).toBeDefined();
    expect(bridge.requests.length).toBe(before + 1);
    expect(replies.filter((r) => r.id === id)).toHaveLength(1);
  });

  it("no invalid vector below the STDIO input limit produces any request over STDIO", async () => {
    const lineBytes = (tool: string, args: unknown) => Buffer.byteLength(`${JSON.stringify(callMessage(Number.MAX_SAFE_INTEGER, tool, args))}\n`);
    const sized = invalid.filter((v) => lineBytes(v.tool, v.args) <= MAX_INPUT_BYTES);
    expect(sized.length).toBeGreaterThan(900);
    // Everything that was sent over HTTP before (arguments below 900 000 bytes) must still be sent.
    const sentBefore = invalid.filter((v) => Buffer.byteLength(JSON.stringify(v.args)) < 900_000);
    const sizedIds = new Set(sized.map((v) => v.id));
    expect(sentBefore.filter((v) => !sizedIds.has(v.id)).map((v) => v.id)).toEqual([]);
    const omitted = invalid.filter((v) => !sizedIds.has(v.id)).map((v) => `${v.id}: ${lineBytes(v.tool, v.args)} bytes exceed the input limit`);
    console.log(`STDIO isolation: sent ${sized.length} of ${invalid.length} invalid vectors (previously ${sentBefore.length}); omitted ${omitted.length}`);
    for (const entry of omitted) console.log(`  omitted ${entry}`);

    const before = bridge.requests.length;
    const sentIds: [string, number][] = [];
    for (const vector of sized) {
      const id = nextId++;
      sentIds.push([vector.id, id]);
      send(callMessage(id, vector.tool, vector.args));
      await replyTo(id);
    }
    // One more round trip, so that a late or duplicate reply has had its chance to arrive.
    const last = nextId++;
    send({ jsonrpc: "2.0", id: last, method: "ping" });
    await replyTo(last);
    const counts = new Map<number | string, number>();
    for (const reply of replies) if (reply.id !== undefined) counts.set(reply.id, (counts.get(reply.id) ?? 0) + 1);
    expect(sentIds.filter(([, id]) => counts.get(id) !== 1).map(([vectorId, id]) => `${vectorId}: ${counts.get(id) ?? 0} replies`)).toEqual([]);
    expect(replies.filter((r) => typeof r.id !== "number" || r.id < 1 || r.id > last)).toEqual([]);
    expect(foreignLines).toEqual([]);
    expect(bridge.requests.length).toBe(before);
  }, 180000);
});
