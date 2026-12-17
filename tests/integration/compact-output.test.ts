import { restoreImageToolSchemas } from "../helpers/image-tools.js";
import { PassThrough } from "node:stream";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { expect, it } from "vitest";
import { commonOutputSchema, noInputSchema } from "../../src/bridge/schemas.js";
import { createSdkServer } from "../../src/sdk/adapter.js";
import { readOnlyAnnotations } from "../../src/tools/common.js";
import { baseEnv, ENTRY, startMockBridge, TOKEN } from "../helpers/stdio.js";

const specific = new Set([
  "blender_edit_material_graph", "blender_list_shader_capabilities", "blender_get_shader_capabilities",
  "blender_list_materials", "blender_get_material", "blender_get_material_graph", "blender_measure",
  "blender_show_preview", "blender_list_skills", "blender_get_skill"
]);

it("publishes 70 minimal outputs and preserves successful and failed calls through the SDK client", async () => {
  const bridge = await startMockBridge();
  const client = new Client({ name: "compact-output", version: "1" });
  try {
    await client.connect(new StdioClientTransport({
      command: process.execPath, args: [ENTRY], stderr: "pipe",
      env: baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_BRIDGE_URL: bridge.url, BLENDER_PREVIEW_UI: "on" })
    }));
    // listTools populates the SDK client's output validators before callTool.
    const { tools: published, nextCursor } = await client.listTools();
    const tools = restoreImageToolSchemas(published);
    expect(nextCursor).toBeUndefined();
    expect(new Set(tools.map(t => t.name)).size).toBe(80);
    const generic = tools.filter(t => !specific.has(t.name));
    expect(generic).toHaveLength(70);
    for (const tool of generic) expect(tool.outputSchema, tool.name).toStrictEqual({ type: "object" });
    for (const tool of tools.filter(t => specific.has(t.name))) expect(tool.outputSchema?.properties).toBeDefined();
    // H11 line plus the caps for the file and scene tools (9000), scene controls (5000) and append (7000), see scripts/check-catalog-budget.mjs.
    expect(Buffer.byteLength(JSON.stringify({ tools }))).toBeLessThanOrEqual(192847 + 9000 + 5000 + 7000);

    const call = () => client.callTool({ name: "blender_get_status", arguments: {} });
    const ok = await call();
    expect(ok.isError).toBeUndefined();
    expect(ok.structuredContent).toEqual({ ok: true, request_id: bridge.requests[0]!.id,
      result: { name: "Mock" }, warnings: [] });
    expect(ok.content).toEqual([{ type: "text", text: "Blender status retrieved." }]);
    bridge.mode = "bridge_error";
    const failure = await call();
    expect(failure.isError).toBe(true);
    expect(failure.structuredContent).toMatchObject({ ok: false, request_id: bridge.requests[1]!.id,
      error: { code: "OBJECT_NOT_FOUND", message: expect.any(String) as unknown } });
    expect(failure.content).toEqual([{ type: "text", text: expect.stringMatching(/^OBJECT_NOT_FOUND: /) as unknown }]);
  } finally {
    await client.close();
    await bridge.close();
  }
}, 30000);

it("still rejects a malformed success envelope on the server", async () => {
  const server = createSdkServer("1", "validation probe", "");
  server.registerTool("probe", {
    title: "Probe", description: "Malformed output", annotations: readOnlyAnnotations,
    inputSchema: noInputSchema, outputSchema: commonOutputSchema
  }, () => Promise.resolve({ content: [], structuredContent: { ok: "wrong type" } }));
  const input = new PassThrough();
  const output = new PassThrough();
  const connection = server.prepareStdio(input, output, 1024 * 1024);
  const client = new Client({ name: "server-validation", version: "1" });
  try {
    await connection.connect();
    await client.connect(new StdioServerTransport(output, input));
    await client.listTools();
    const response = await client.callTool({ name: "probe", arguments: {} });
    expect(response.isError).toBe(true);
    expect(response.content).toEqual([{ type: "text", text: expect.stringContaining("Output validation error") as unknown }]);
  } finally {
    await client.close();
    await connection.close();
  }
});
