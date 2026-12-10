import { expect, it } from "vitest";
import { loadVectors } from "../contract/data.js";
import { startMockBridge } from "../contract/harness.js";
import { baseEnv, startChild, TOKEN } from "../helpers/stdio.js";

it("preserves the modifier and mesh edit contracts through the STDIO child", async () => {
  const bridge = await startMockBridge();
  const child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_BRIDGE_URL: bridge.url.href }));
  try {
    await child.initialize();
    const vectors = loadVectors().filter(({ tool, id, expect }) =>
      ["add_modifier", "edit_mesh"].includes(tool) &&
      (expect === "reject" || id.includes("/positive/")));
    expect(vectors.filter(({ id }) => id.endsWith(".min"))).toHaveLength(13);
    for (const vector of vectors) {
      const before = bridge.requests.length;
      child.send({
        jsonrpc: "2.0",
        id: vector.id,
        method: "tools/call",
        params: { name: `blender_${vector.tool}`, arguments: vector.args }
      });
      const { result } = await child.reply(vector.id);
      const requests = bridge.requests.slice(before);
      if (vector.expect === "accept") {
        expect(result?.isError, vector.id).not.toBe(true);
        expect(requests, vector.id).toHaveLength(1);
        expect(requests[0]?.operation, vector.id).toBe(vector.tool);
        expect(requests[0]?.args, vector.id).toEqual(vector.wire ?? vector.args);
      } else {
        expect(requests, vector.id).toHaveLength(0);
        const content = result?.content as { type: string; text?: string }[] | undefined;
        expect(result?.isError, vector.id).toBe(true);
        expect(content, vector.id).toHaveLength(1);
        expect(content?.[0]?.type, vector.id).toBe("text");
        expect(content?.[0]?.text, vector.id).toMatch(/^MCP error -32602/);
        expect(result?.structuredContent, vector.id).toBeUndefined();
      }
    }
  } finally {
    child.kill();
    await bridge.close();
  }
}, 60000);
