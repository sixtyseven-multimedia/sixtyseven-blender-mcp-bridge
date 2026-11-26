import { z } from "zod";
import http from "node:http";
import type { AddressInfo } from "node:net";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { BlenderBridgeClient } from "../../src/bridge/client.js";
import type { AppConfig } from "../../src/config.js";
import { createLogger } from "../../src/logger.js";
import { createExpressApp } from "../../src/transport.js";
import { startFakeBridge, type FakeBridge } from "../fake_bridge/server.js";

describe("HTTP transport contract", () => {
  let bridge: FakeBridge;
  let server: http.Server;
  let baseUrl: string;

  beforeEach(async () => {
    bridge = await startFakeBridge("transport-test-token");

    const config: AppConfig = {
      mcpHost: "127.0.0.1",
      mcpPort: 0,
      mcpPath: "/mcp",
      blenderBridgeUrl: bridge.url,
      blenderBridgeToken: "transport-test-token",
      commandTimeoutMs: 100,
      renderTimeoutMs: 100,
      logLevel: "error",
      unsafeBridgeUrlOverride: false
    };

    const client = new BlenderBridgeClient({
      bridgeUrl: bridge.url,
      token: config.blenderBridgeToken,
      commandTimeoutMs: 100,
      renderTimeoutMs: 100,
      logger: createLogger("error")
    });

    server = http.createServer(
      createExpressApp(config, client, createLogger("error"))
    );

    await new Promise<void>((resolve, reject) => {
      server.once("error", reject);
      server.listen(0, "127.0.0.1", resolve);
    });

    const address = server.address() as AddressInfo;
    baseUrl = `http://127.0.0.1:${address.port}`;
  });

  afterEach(async () => {
    try {
      if (server?.listening) {
        await new Promise<void>((resolve, reject) => {
          server.close((error) => {
            if (error) reject(error);
            else resolve();
          });
          server.closeAllConnections();
        });
      }
    } finally {
      await bridge?.close();
    }
  });

  const request = async (
    path: string,
    method = "GET",
    headers: Record<string, string> = {},
    body?: string
  ): Promise<{
    status: number;
    headers: http.IncomingHttpHeaders;
    body: string;
  }> => {
    return new Promise((resolve, reject) => {
      const req = http.request(
        `${baseUrl}${path}`,
        { method, headers },
        (res) => {
          let data = "";
          res.setEncoding("utf8");
          res.on("data", (chunk: string) => {
            data += chunk;
          });
          res.on("error", reject);
          res.on("end", () => {
            resolve({
              status: res.statusCode ?? 0,
              headers: res.headers,
              body: data
            });
          });
        }
      );

      req.setTimeout(3000, () => {
        req.destroy(new Error("HTTP probe timed out"));
      });

      req.on("error", reject);
      req.end(body);
    });
  };

  it("accepts a valid loopback host", async () => {
    const res = await request("/healthz");

    expect(res.status).toBe(200);
    expect(JSON.parse(res.body)).toMatchObject({
      ok: true,
      status: "running"
    });
    expect(res.headers["x-powered-by"]).toBeUndefined();
  });

  it("rejects an unauthorized host", async () => {
    const res = await request("/healthz", "GET", {
      Host: "untrusted.example"
    });

    expect(res.status).toBe(403);
    expect(JSON.parse(res.body)).toEqual({
      ok: false,
      error: "Host header is not allowed."
    });
  });

  it("rejects malformed JSON", async () => {
    const res = await request(
      "/mcp",
      "POST",
      { "Content-Type": "application/json" },
      '{"broken":'
    );

    expect(res.status).toBe(400);
    expect(JSON.parse(res.body)).toEqual({
      ok: false,
      error: "INVALID_JSON"
    });
  });

  it("rejects oversized JSON requests", async () => {
    const body = JSON.stringify({
      payload: "x".repeat(1024 * 1024 + 1)
    });

    const res = await request(
      "/mcp",
      "POST",
      {
        "Content-Type": "application/json",
        "Content-Length": String(Buffer.byteLength(body))
      },
      body
    );

    expect(res.status).toBe(413);
    expect(JSON.parse(res.body)).toEqual({
      ok: false,
      error: "REQUEST_TOO_LARGE"
    });
  });

  it.each(["GET", "DELETE"])(
    "rejects unsupported MCP method %s",
    async (method) => {
      const res = await request("/mcp", method);

      expect(res.status).toBe(405);
      expect(JSON.parse(res.body)).toMatchObject({
        jsonrpc: "2.0",
        error: {
          code: -32000,
          message: "Method not allowed for stateless Streamable HTTP."
        },
        id: null
      });
    }
  );

  it("returns all 38 MCP tools through HTTP POST", async () => {
    const body = JSON.stringify({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/list",
      params: {}
    });

    const res = await request("/mcp", "POST", {
      "Content-Type": "application/json",
      Accept: "application/json, text/event-stream",
      "Content-Length": String(Buffer.byteLength(body))
    }, body);

    expect(res.status).toBe(200);

    const payload = res.headers["content-type"]?.includes("text/event-stream")
      ? res.body.split(/\r?\n/).find(line => line.startsWith("data: "))?.slice(6)
      : res.body;

    expect(payload).toBeDefined();

    const message = z.object({
      jsonrpc: z.literal("2.0"),
      id: z.literal(1),
      error: z.never().optional(),
      result: z.object({
        tools: z.array(z.object({
          name: z.string().min(1)
        }))
      })
    }).parse(JSON.parse(payload!));

    expect(message.jsonrpc).toBe("2.0");
    expect(message.id).toBe(1);
    expect(message.error).toBeUndefined();

    const names = message.result.tools.map(
      (tool: { name: string }) => tool.name
    );

    expect(names).toHaveLength(38);
    expect(new Set(names).size).toBe(38);
    expect(names).toContain("blender_get_shader_capabilities");
    expect(names).toContain("blender_list_shader_capabilities");
  });
});


