import { createHash } from "node:crypto";
import { z } from "zod";
import type { BlenderBridgeClient } from "../bridge/client.js";
import { renderPreviewSchema } from "../bridge/schemas.js";
import { PREVIEW_ERROR_CODES } from "../errors.js";
import { readOnlyAnnotations, type ToolDefinition, type ToolHandlerOptions, type ToolRequestContext, type ToolResult } from "./common.js";
import { renderPreview } from "./render-core.js";
import { UI_PREVIEW } from "./preview-limits.js";
import { GALLERY_DEFAULT, GALLERY_NAME, PreviewGalleries } from "./preview-gallery.js";

export const PREVIEW_URI = "ui://blender-bridge/preview-v1.html";
export const PREVIEW_MIME = "text/html;profile=mcp-app";
export const PREVIEW_SUCCESS = "Preview ready in the UI. Use its button to share it with the model, then ask in your next message. If no UI is available, use blender_render_preview.";
const FORMAT_MESSAGE = "Use JPEG for the preview UI or use blender_render_preview for PNG.";
const uiInputSchema = renderPreviewSchema.safeExtend({
  format: z.literal(UI_PREVIEW.format, { error: "VALIDATION_ERROR: " + FORMAT_MESSAGE }).default(UI_PREVIEW.format),
  share_with_model: z.boolean().default(false),
  gallery: z.string().regex(GALLERY_NAME).default(GALLERY_DEFAULT),
  slot: z.string().regex(GALLERY_NAME).optional(),
  label: z.string().min(1).max(80).optional()
});
export const SHARED_SUCCESS = "Preview shown in the UI and attached as an image for you. Pass each content item of type image to yourself as an image.";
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
  OBJECT_SHARED_ACROSS_SCENES: "The object is also linked into another scene.",
  MATERIAL_NOT_FOUND: "The requested Blender material was not found.",
  INVALID_OBJECT_TYPE: "The Blender object type is not supported.",
  CAMERA_NOT_FOUND: "A render camera could not be found.",
  PROJECT_ROOT_NOT_CONFIGURED: "The Blender project root is not configured.",
  PATH_OUTSIDE_PROJECT_ROOT: "The requested path is outside the Blender project.",
  TARGET_ALREADY_EXISTS: "The requested target already exists.",
  RENDER_FAILED: "Blender preview rendering failed.",
  BLENDER_CONTEXT_ERROR: "The Blender context does not allow this operation.",
  PROTOCOL_VERSION_MISMATCH: "The Blender bridge protocol version is incompatible.",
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
  OPERATION_CONFLICT: "Blender operation identifiers conflict.",
  INTERNAL_ERROR: "An internal preview error occurred.",
  BRIDGE_UNAVAILABLE: "Blender bridge is unavailable.",
  RESPONSE_TOO_LARGE: "Blender bridge response exceeds the size limit.",
  REQUEST_ID_MISMATCH: "Blender bridge response could not be matched to the request."
} as const satisfies Record<(typeof PREVIEW_ERROR_CODES)[number], string>;
const failureMessageSchema = z.enum([...Object.values(FAILURE_MESSAGES), FORMAT_MESSAGE]);
const WARNING = "Bridge warnings were withheld.";
const uuid = z.string().uuid();
const metadata = z.object({
  mime_type: z.literal(UI_PREVIEW.mimeType),
  width: z.number().int().min(64).max(UI_PREVIEW.maxEdge),
  height: z.number().int().min(64).max(UI_PREVIEW.maxEdge),
  byte_size: z.number().int().min(1).max(UI_PREVIEW.maxBytes),
  render_duration_ms: z.number().int().min(0).max(Number.MAX_SAFE_INTEGER),
  cells: z.array(z.strictObject({
    view: z.enum(["front","back","left","right","top","iso","custom","camera","scene"]),
    azimuth_deg: z.number().min(-180).max(180).optional(), elevation_deg: z.number().min(-89).max(89).optional(),
    frame: z.int().min(1).max(3000).optional()
  })).max(8).optional(),
  section_uncapped: z.boolean().optional()
}).strict();
export const previewOutputSchema = z.object({
  ok: z.boolean(),
  result: metadata.optional(),
  warnings: z.array(z.literal(WARNING)).max(1).optional(),
  request_id: uuid.optional(),
  gallery: z.object({ name: z.string(), entry_id: z.string(), position: z.int().min(1), count: z.int().min(1), replaced: z.boolean() }).strict().optional(),
  error: z.object({ code: z.enum(PREVIEW_ERROR_CODES), message: failureMessageSchema }).strict().optional()
}).strict();

export const previewUiTool: ToolDefinition = {
  name: "blender_show_preview", title: "Show Blender Preview",
  description: "Render a JPEG preview in an interactive UI with a 256 KiB budget. The newest UI also shows recent renders of the same gallery (default recent); a slot replaces its earlier entry. By default sharing with the model requires a user click and a subsequent message; share_with_model:true also returns the image to you in the same result. Use blender_render_preview for native MCP image output or clients without a UI.",
  operation: "render_preview", inputSchema: uiInputSchema, outputSchema: previewOutputSchema,
  annotations: readOnlyAnnotations, readOnly: true, timeoutKind: "render", text: () => PREVIEW_SUCCESS,
  meta: { ui: { resourceUri: PREVIEW_URI }, "openai/outputTemplate": PREVIEW_URI }
};

const requestId = (value: unknown): { request_id?: string } => {
  const parsed = uuid.safeParse(value);
  return parsed.success ? { request_id: parsed.data } : {};
};

export const previewFailure = (code: unknown, id?: unknown, formatError = false): ToolResult => {
  const normalized = PREVIEW_ERROR_CODES.find(candidate => candidate === code) ?? "INTERNAL_ERROR";
  const message = formatError ? FORMAT_MESSAGE : FAILURE_MESSAGES[normalized];
  return {
    isError: true,
    content: [{ type: "text", text: `${normalized}: ${message}` }],
    structuredContent: { ok: false, error: { code: normalized, message }, ...requestId(id) }
  };
};

/** Explicit allowlist, never spread bridge data into a client-visible object. */
export const makePreviewUiHandler = (client: BlenderBridgeClient, options: ToolHandlerOptions,
  galleries = new PreviewGalleries()) =>
  async (args: unknown, extra?: ToolRequestContext): Promise<ToolResult> => {
    let id: string | undefined;
    try {
      const input = uiInputSchema.safeParse(args ?? {});
      if (!input.success) {
        return previewFailure("VALIDATION_ERROR", undefined, input.error.issues.some(issue => issue.path[0] === "format"));
      }
      const { share_with_model: share, gallery, slot, label, ...renderInput } = input.data;
      const outcome = await renderPreview(client, { ...renderInput, max_bytes: UI_PREVIEW.maxBytes },
        options.renderTimeoutMs, extra?.signal);
      if (!outcome.ok) {
        const failure = previewFailure(outcome.error.code, outcome.error.requestId);
        if (outcome.error.code === "VALIDATION_ERROR" &&
            outcome.error.message === "Modeling views require base meshes without active modifiers.") {
          return { ...failure, content: [{ type: "text", text:
            "VALIDATION_ERROR: Modeling previews require base meshes in Object Mode without shape keys or active modifiers. " +
            "Select compatible meshes with focus_names, or use scene mode with a camera."
          }] };
        }
        return failure;
      }
      const bridge = outcome.bridge;
      id = bridge.requestId;
      const raw = z.object({
        mime_type: metadata.shape.mime_type, width: metadata.shape.width, height: metadata.shape.height,
        byte_size: metadata.shape.byte_size, render_duration_ms: metadata.shape.render_duration_ms,
        cells: metadata.shape.cells, section_uncapped: metadata.shape.section_uncapped,
        evaluation_mode: z.enum(["base_mesh", "viewport"]).optional().catch(undefined),
        image_base64: z.string().min(4).max(UI_PREVIEW.maxBase64)
      }).safeParse(bridge.result);
      if (!raw.success) return previewFailure("RENDER_FAILED", id);
      const r = raw.data;
      // Scan without a repeated group. The canonical round trip below checks padding.
      if (r.image_base64.length % 4 !== 0 || /[^A-Za-z0-9+/=]/.test(r.image_base64)) {
        return previewFailure("RENDER_FAILED", id);
      }
      const bytes = Buffer.from(r.image_base64, "base64");
      const signature = bytes[0] === 255 && bytes[1] === 216 && bytes[2] === 255;
      if (!signature || bytes.length !== r.byte_size || bytes.toString("base64") !== r.image_base64) {
        return previewFailure("RENDER_FAILED", id);
      }
      const sha256 = createHash("sha256").update(bytes).digest("hex");
      const added = galleries.add(gallery, { base64: r.image_base64, mimeType: r.mime_type, sha256,
        width: r.width, height: r.height, bytes: bytes.length }, { slot, label });
      const lead = share ? SHARED_SUCCESS : PREVIEW_SUCCESS;
      const text = r.evaluation_mode === "base_mesh" ? lead + " Base meshes only. Modifiers were skipped." : lead;
      return {
        content: share
          ? [{ type: "text", text }, { type: "image", data: r.image_base64, mimeType: r.mime_type }]
          : [{ type: "text", text }],
        structuredContent: { ok: true, result: metadata.parse({
          mime_type: r.mime_type, width: r.width, height: r.height,
          byte_size: r.byte_size, render_duration_ms: r.render_duration_ms, cells: r.cells, section_uncapped: r.section_uncapped
        }), warnings: bridge.warnings.length ? [WARNING] : [], ...requestId(id),
        gallery: { name: gallery, entry_id: added.entry.id, position: added.entries.indexOf(added.entry) + 1,
          count: added.entries.length, replaced: added.replaced } },
        _meta: { "blenderBridge/image": {
          base64: r.image_base64, mimeType: r.mime_type, sha256, width: r.width, height: r.height
        }, "blenderBridge/gallery": { name: gallery, current: added.entry.id, entries: added.entries.map(entry => ({
          id: entry.id, ...(entry.slot === undefined ? {} : { slot: entry.slot }),
          ...(entry.label === undefined ? {} : { label: entry.label }),
          created_at: new Date(entry.createdAt).toISOString(), mimeType: entry.mimeType, sha256: entry.sha256,
          width: entry.width, height: entry.height,
          // The current image travels once, in blenderBridge/image.
          ...(entry === added.entry ? {} : { base64: entry.base64 })
        })) }, ...(share ? { "blenderBridge/sharedWithModel": true } : {}) }
      };
    } catch {
      return previewFailure("INTERNAL_ERROR", id);
    }
  };
