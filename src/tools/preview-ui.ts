import { createHash } from "node:crypto";
import { z } from "zod";
import type { BlenderBridgeClient } from "../bridge/client.js";
import { renderPreviewSchema } from "../bridge/schemas.js";
import { ERROR_CODES, normalizeErrorCode, type ErrorCode } from "../errors.js";
import { readOnlyAnnotations, type ToolDefinition, type ToolHandlerOptions, type ToolRequestContext, type ToolResult } from "./common.js";
import { renderPreview } from "./render-core.js";
import { MAX_IMAGE_BASE64, MAX_IMAGE_BYTES, MAX_IMAGE_EDGE } from "./preview-limits.js";

export const PREVIEW_URI = "ui://blender-bridge/preview-v1.html";
export const PREVIEW_MIME = "text/html;profile=mcp-app";
export const PREVIEW_SUCCESS = "Preview ready in the UI. Use its button to share it with the model, then ask in your next message. If no UI is available, use blender_render_preview.";
const FAILURE_MESSAGES = {
  AUTH_REQUIRED: "Blender bridge authentication is required.",
  AUTH_INVALID: "Blender bridge authentication failed.",
  REQUEST_TOO_LARGE: "Preview request exceeds the size limit.",
  INVALID_JSON: "Blender bridge returned invalid JSON.",
  INVALID_REQUEST: "Preview request is invalid.",
  UNSUPPORTED_OPERATION: "Preview rendering is not supported.",
  VALIDATION_ERROR: "Preview input did not match the required schema.",
  QUEUE_FULL: "Blender command queue is full.",
  COMMAND_TIMEOUT: "Blender preview timed out.",
  BRIDGE_STOPPING: "Blender bridge is stopping.",
  OBJECT_NOT_FOUND: "The requested Blender object was not found.",
  OBJECT_NAME_CONFLICT: "A Blender object name is already in use.",
  MATERIAL_NOT_FOUND: "The requested Blender material was not found.",
  INVALID_OBJECT_TYPE: "The Blender object type is not supported.",
  CAMERA_NOT_FOUND: "A render camera could not be found.",
  PROJECT_ROOT_NOT_CONFIGURED: "The Blender project root is not configured.",
  PATH_OUTSIDE_PROJECT_ROOT: "The requested path is outside the Blender project.",
  TARGET_ALREADY_EXISTS: "The requested target already exists.",
  RENDER_FAILED: "Blender preview rendering failed.",
  BLENDER_CONTEXT_ERROR: "The Blender context does not allow this operation.",
  PROTOCOL_VERSION_MISMATCH: "The Blender bridge protocol version is incompatible.",
  REVISION_CONFLICT: "Blender revision no longer matches.",
  SELECTION_EMPTY: "The Blender selection is empty.",
  BUDGET_EXCEEDED: "Blender preview exceeds the allowed budget.",
  GEOMETRY_REJECTED: "Blender rejected the requested geometry.",
  OPERATION_ABORTED: "Blender stopped the operation.",
  ROLLBACK_INCOMPLETE: "Blender could not finish rollback.",
  OPERATION_CONFLICT: "Blender operation identifiers conflict.",
  INTERNAL_ERROR: "An internal preview error occurred.",
  BRIDGE_UNAVAILABLE: "Blender bridge is unavailable.",
  RESPONSE_TOO_LARGE: "Blender bridge response exceeds the size limit.",
  REQUEST_ID_MISMATCH: "Blender bridge response could not be matched to the request."
} as const satisfies Record<ErrorCode, string>;
const failureMessageSchema = z.enum(Object.values(FAILURE_MESSAGES));
const WARNING = "Bridge warnings were withheld.";
const uuid = z.string().uuid();
const metadata = z.object({
  mime_type: z.enum(["image/png", "image/jpeg"]),
  width: z.number().int().min(64).max(MAX_IMAGE_EDGE),
  height: z.number().int().min(64).max(MAX_IMAGE_EDGE),
  byte_size: z.number().int().min(1).max(MAX_IMAGE_BYTES),
  render_duration_ms: z.number().int().min(0).max(Number.MAX_SAFE_INTEGER)
}).strict();
export const previewOutputSchema = z.object({
  ok: z.boolean(),
  result: metadata.optional(),
  warnings: z.array(z.literal(WARNING)).max(1).optional(),
  request_id: uuid.optional(),
  error: z.object({ code: z.enum(ERROR_CODES), message: failureMessageSchema }).strict().optional()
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

export const previewFailure = (code: unknown, id?: unknown): ToolResult => {
  const normalized = normalizeErrorCode(code);
  const message = FAILURE_MESSAGES[normalized];
  return {
    isError: true,
    content: [{ type: "text", text: `${normalized}: ${message}` }],
    structuredContent: { ok: false, error: { code: normalized, message }, ...requestId(id) }
  };
};

/** Explicit allowlist, never spread bridge data into a client-visible object. */
export const makePreviewUiHandler = (client: BlenderBridgeClient, options: ToolHandlerOptions) =>
  async (args: unknown, extra?: ToolRequestContext): Promise<ToolResult> => {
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
        image_base64: z.string().min(4).max(MAX_IMAGE_BASE64)
      }).safeParse(bridge.result);
      if (!raw.success) return previewFailure("RENDER_FAILED", id);
      const r = raw.data;
      // Scan without a repeated group. The canonical round trip below checks padding.
      if (r.image_base64.length % 4 !== 0 || /[^A-Za-z0-9+/=]/.test(r.image_base64)) {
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
