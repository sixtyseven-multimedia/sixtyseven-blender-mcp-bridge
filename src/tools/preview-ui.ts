import { createHash } from "node:crypto";
import { z } from "zod";
import type { BlenderBridgeClient } from "../bridge/client.js";
import { renderPreviewSchema } from "../bridge/schemas.js";
import { ERROR_CODES, normalizeErrorCode } from "../errors.js";
import { readOnlyAnnotations, type ToolDefinition, type ToolHandlerOptions, type ToolResult } from "./common.js";
import { renderPreview } from "./render-core.js";

export const PREVIEW_URI = "ui://blender-bridge/preview-v1.html";
export const PREVIEW_MIME = "text/html;profile=mcp-app";
export const PREVIEW_SUCCESS = "Preview ready in the UI. Use its button to share it with the model, then ask in your next message. If no UI is available, use blender_render_preview.";
const FAILURE = "Blender preview could not be completed.";
const WARNING = "Bridge warnings were withheld.";
const uuid = z.string().uuid();
const metadata = z.object({
  mime_type: z.enum(["image/png", "image/jpeg"]),
  width: z.number().int().min(64).max(1024),
  height: z.number().int().min(64).max(1024),
  byte_size: z.number().int().min(1).max(2 * 1024 * 1024),
  render_duration_ms: z.number().int().min(0).max(Number.MAX_SAFE_INTEGER)
}).strict();
export const previewOutputSchema = z.object({
  ok: z.boolean(),
  result: metadata.optional(),
  warnings: z.array(z.literal(WARNING)).max(1).optional(),
  request_id: uuid.optional(),
  error: z.object({ code: z.enum(ERROR_CODES), message: z.literal(FAILURE) }).strict().optional()
}).strict();

export const previewUiTool: ToolDefinition = {
  name: "blender_show_preview", title: "Show Blender Preview",
  description: "Render a preview in an interactive UI. Sharing with the model requires a user click and a subsequent message. Use blender_render_preview for native MCP image output or clients without a UI.",
  operation: "render_preview", inputSchema: renderPreviewSchema, outputSchema: previewOutputSchema,
  annotations: readOnlyAnnotations, readOnly: true, timeoutKind: "render", text: () => PREVIEW_SUCCESS,
  meta: { ui: { resourceUri: PREVIEW_URI }, "openai/outputTemplate": PREVIEW_URI }
};

const requestId = (value: unknown): { request_id?: string } => {
  const parsed = uuid.safeParse(value);
  return parsed.success ? { request_id: parsed.data } : {};
};

export const previewFailure = (code: unknown, id?: unknown): ToolResult => ({
  isError: true,
  content: [{ type: "text", text: `${normalizeErrorCode(code)}: ${FAILURE}` }],
  structuredContent: { ok: false, error: { code: normalizeErrorCode(code), message: FAILURE }, ...requestId(id) }
});

/** Explicit allowlist, never spread bridge data into a client-visible object. */
export const makePreviewUiHandler = (client: BlenderBridgeClient, options: ToolHandlerOptions) =>
  async (args: unknown, extra?: { signal?: AbortSignal }): Promise<ToolResult> => {
    let id: string | undefined;
    try {
      const input = renderPreviewSchema.safeParse(args ?? {});
      if (!input.success) return previewFailure("VALIDATION_ERROR");
      const outcome = await renderPreview(client, input.data, options.renderTimeoutMs, extra?.signal);
      if (!outcome.ok) return previewFailure(outcome.error.code, outcome.error.requestId);
      const bridge = outcome.bridge;
      id = bridge.requestId;
      const raw = z.object({
        mime_type: metadata.shape.mime_type, width: metadata.shape.width, height: metadata.shape.height,
        byte_size: metadata.shape.byte_size, render_duration_ms: metadata.shape.render_duration_ms,
        image_base64: z.string().min(4).max(4 * Math.ceil(2 * 1024 * 1024 / 3))
      }).safeParse(bridge.result);
      if (!raw.success) return previewFailure("RENDER_FAILED", id);
      const r = raw.data;
      if (!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(r.image_base64)) {
        return previewFailure("RENDER_FAILED", id);
      }
      const bytes = Buffer.from(r.image_base64, "base64");
      const signature = r.mime_type === "image/png" ? bytes.subarray(0, 8).equals(Buffer.from([137,80,78,71,13,10,26,10])) :
        bytes[0] === 255 && bytes[1] === 216 && bytes[2] === 255;
      if (!signature || bytes.length !== r.byte_size || bytes.toString("base64") !== r.image_base64) {
        return previewFailure("RENDER_FAILED", id);
      }
      return {
        content: [{ type: "text", text: PREVIEW_SUCCESS }],
        structuredContent: { ok: true, result: metadata.parse({
          mime_type: r.mime_type, width: r.width, height: r.height,
          byte_size: r.byte_size, render_duration_ms: r.render_duration_ms
        }), warnings: bridge.warnings.length ? [WARNING] : [], ...requestId(id) },
        _meta: { "blenderBridge/image": {
          base64: r.image_base64, mimeType: r.mime_type,
          sha256: createHash("sha256").update(bytes).digest("hex"), width: r.width, height: r.height
        } }
      };
    } catch {
      return previewFailure("INTERNAL_ERROR", id);
    }
  };
