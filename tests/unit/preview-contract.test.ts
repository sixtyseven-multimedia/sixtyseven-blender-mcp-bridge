import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { z } from "zod";
import { assertPreviewCatalog, assertNoPreviewLeak } from "../helpers/preview-contract.js";
import { effectiveTools, TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";
import { previewUiTool, previewFailure } from "../../src/tools/preview-ui.js";
import { PREVIEW_ERROR_CODES } from "../../src/errors.js";
import { loadConfig } from "../../src/config.js";
import { startStdioServer } from "../../src/stdio-server.js";
import { BlenderBridgeClient } from "../../src/bridge/client.js";
import { createLogger } from "../../src/logger.js";
import { PassThrough } from "node:stream";

const config = loadConfig({ BLENDER_BRIDGE_TOKEN: "x", BLENDER_PREVIEW_UI: "on" });
describe("targeted preview contract controls", () => {
  it("B1 maps each code to the independent fixed expectation and rejects unknown codes", () => {
    const expected = JSON.parse(readFileSync(new URL("../fixtures/preview/error-messages.json", import.meta.url), "utf8")) as Record<string, string>;
    Object.assign(expected, {
      ANIMATION_FOREIGN: "Foreign animation is read-only.",
      ANIMATED_CHANNEL: "Object is animated.",
      NOT_AT_REST_FRAME: "Return to the first frame.",
      TIMELINE_CONFLICT: "Frame outside timeline.",
      UNSUPPORTED_CHANNEL: "Unsupported animation channel.",
      COUPLING_CYCLE: "Invalid dependency chain.",
      HANDOVER_DISCONTINUITY: "Handover would cause a jump.",
      REFERENCED_BY_ANIMATION: "Animation references this target.",
      REVISION_CONFLICT: "Blender revision no longer matches.",
      SELECTION_EMPTY: "The Blender selection is empty.",
      BUDGET_EXCEEDED: "Preview exceeds the UI byte budget. Use a smaller preview or blender_render_preview.",
      GEOMETRY_REJECTED: "Blender rejected the requested geometry.",
      OPERATION_ABORTED: "Blender stopped the operation.",
      ROLLBACK_INCOMPLETE: "Blender could not finish rollback.",
      OPERATION_CONFLICT: "Blender operation identifiers conflict."
    });
    expect(Object.keys(expected).sort()).toEqual([...PREVIEW_ERROR_CODES].sort());
    expect(new Set(Object.values(expected)).size).toBe(Object.keys(expected).length);
    for (const [code, message] of Object.entries(expected)) {
      const result = previewFailure(code);
      expect(result.structuredContent).toEqual({ ok: false, error: { code, message } });
      expect(result.content).toEqual([{ type: "text", text: `${code}: ${message}` }]);
      expect(result.isError).toBe(true);
      expect(result._meta).toBeUndefined();
    }
    const unknown = previewFailure("PRIVATE_UNRECOGNIZED_CODE");
    expect(unknown.structuredContent).toEqual({ ok: false, error: { code: "INTERNAL_ERROR", message: expected.INTERNAL_ERROR } });
    expect(JSON.stringify(unknown)).not.toContain("PRIVATE_UNRECOGNIZED_CODE");
  });
  it("Q1 oracle detects missing, extra, duplicate and changed descriptors", () => {
    const ref = JSON.parse(readFileSync(new URL("../fixtures/preview/on.json", import.meta.url), "utf8")) as { tools: { name: string; inputSchema: object; annotations: object; _meta?: object }[] };
    expect(() => assertPreviewCatalog(ref.tools, ref.tools)).not.toThrow();
    expect(() => assertPreviewCatalog(ref.tools.slice(1), ref.tools)).toThrow("missing");
    expect(() => assertPreviewCatalog([...ref.tools, { name: "blender_extra" }], ref.tools)).toThrow("additional");
    expect(() => assertPreviewCatalog([...ref.tools, ref.tools[0]!], ref.tools)).toThrow("duplicate");
    for (const field of ["inputSchema", "annotations", "_meta"] as const) {
      const altered = structuredClone(ref.tools);
      altered[altered.length - 1]![field] = { changed: true };
      expect(() => assertPreviewCatalog(altered, ref.tools)).toThrow("changed");
    }
  });
  it("Q1 catalog is recomputed, duplicate optional name refused before transport", async () => {
    const extra = { ...previewUiTool, inputSchema: z.object({}) };
    const logger = createLogger("error", () => {});
    const client = new BlenderBridgeClient({ bridgeUrl: config.blenderBridgeUrl, token: "x", commandTimeoutMs: 1000, renderTimeoutMs: 1000, logger });
    TOOL_DEFINITIONS.push(extra);
    try {
      expect(effectiveTools(config).filter((t) => t.name === extra.name)).toHaveLength(2);
      const stdin = new PassThrough(), stdout = new PassThrough();
      let bytes = 0; stdout.on("data", (b: Buffer) => { bytes += b.length; });
      await expect(startStdioServer(config, client, logger, { stdin, stdout, exit: () => {} })).rejects.toThrow("catalog");
      expect(stdin.listenerCount("data")).toBe(0); expect(bytes).toBe(0);
    } finally { TOOL_DEFINITIONS.pop(); }
  });
  it("Q3 leak criterion rejects forwarding bridge texts", () => {
    expect(() => assertNoPreviewLeak({ _meta: { image: "MARKER" } }, "", "MARKER")).not.toThrow();
    expect(() => assertNoPreviewLeak({ structuredContent: { warnings: ["MARKER"] } }, "", "MARKER")).toThrow("leak");
    expect(() => assertNoPreviewLeak({}, "MARKER", "MARKER")).toThrow("leak");
  });
});
