// Regression guard for the custom sweep schema and its published JSON Schema.
// Ported from diagnostics/form-schema-regression.mjs; imports from src so that no stale build is tested.
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { describe, expect, it, vi } from "vitest";
import type { BlenderBridgeClient } from "../../src/bridge/client.js";
import { customSweep } from "../../src/bridge/form-schemas.js";
import type { AppConfig } from "../../src/config.js";
import { effectiveTools, registerTools } from "../../src/tools/register-tools.js";

const base = {
  name: "Regression",
  path: [
    [0, 0, 0],
    [4, 0, 0]
  ],
  profile: [
    [-1, -1],
    [1, -1],
    [1, 1],
    [-1, 1]
  ],
  caps: true
};

const withFirstProfilePoint = (point: unknown[]) => ({ ...base, profile: [point, ...base.profile.slice(1)] });

describe("custom sweep input schema", () => {
  it.each([
    ["the base profile", base],
    [
      "coordinates on the bounds",
      {
        ...base,
        profile: [
          [-1000, -1000],
          [1000, -1000],
          [1000, 1000],
          [-1000, 1000]
        ]
      }
    ]
  ])("accepts %s", (_label, input) => {
    expect(customSweep.safeParse(input).success).toBe(true);
  });

  it.each([
    ["a coordinate with one value", withFirstProfilePoint([1])],
    ["a coordinate with three values", withFirstProfilePoint([1, 2, 3])],
    ["a string coordinate", withFirstProfilePoint(["1", 2])],
    ["a coordinate above the upper bound", withFirstProfilePoint([1000.001, 0])],
    ["a coordinate below the lower bound", withFirstProfilePoint([-1000.001, 0])],
    ["NaN", withFirstProfilePoint([Number.NaN, 0])],
    ["Infinity", withFirstProfilePoint([Number.POSITIVE_INFINITY, 0])],
    [
      "a degenerate path",
      {
        ...base,
        path: [
          [0, 0, 0],
          [0, 0, 0]
        ]
      }
    ],
    ["caps on an open profile", { ...base, closed_profile: false }],
    ["duplicate profile points", { ...base, profile: [base.profile[0], base.profile[0], base.profile[2]] }]
  ])("rejects %s", (_label, input) => {
    expect(customSweep.safeParse(input).success).toBe(false);
  });
});

describe("custom sweep publication", () => {
  it("publishes every tool once and profile points as homogeneous bounded number arrays", async () => {
    const call = vi.fn(() => Promise.reject(new Error("Discovery must not call Blender")));
    const server = new McpServer({ name: "form-regression", version: "0.1.0" });
    const client = new Client({ name: "regression", version: "1" });
    const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();
    const config = { commandTimeoutMs: 100, renderTimeoutMs: 100 } as AppConfig;
    registerTools(server, { call } as unknown as BlenderBridgeClient, config);
    try {
      await server.connect(serverTransport);
      await client.connect(clientTransport);
      const { tools, nextCursor } = await client.listTools();
      const names = tools.map((tool) => tool.name);

      expect(nextCursor).toBeUndefined();
      expect(new Set(names).size).toBe(names.length);
      expect([...names].sort()).toEqual(effectiveTools(config).map((tool) => tool.name).sort());
      expect(names).toEqual(
        expect.arrayContaining([
          "blender_sweep_custom_profile",
          "blender_evaluate_mesh",
          "blender_analyze_geometry",
          "blender_boolean"
        ])
      );

      const sweep = tools.find((tool) => tool.name === "blender_sweep_custom_profile");
      const profile = sweep?.inputSchema.properties?.profile as { items?: Record<string, unknown> } | undefined;
      const point = profile?.items;
      expect(point).toMatchObject({ type: "array", minItems: 2, maxItems: 2 });
      expect(point, "Tuple prefixItems must not reappear").not.toHaveProperty("prefixItems");
      expect(point?.items).toMatchObject({ type: "number", minimum: -1000, maximum: 1000 });
      expect(call).not.toHaveBeenCalled();
    } finally {
      await client.close();
      await server.close();
    }
  });
});
