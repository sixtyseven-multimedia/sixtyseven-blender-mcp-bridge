import { readFileSync } from "node:fs";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { BlenderBridgeClient, type BridgeCallOptions } from "../../src/bridge/client.js";
import type { BridgeOperation } from "../../src/bridge/protocol.js";
import { resolveEntryConfig } from "../../src/entry-config.js";
import { createLogger } from "../../src/logger.js";
import { makePreviewUiHandler, PREVIEW_MIME, PREVIEW_URI, previewFailure, previewUiTool } from "../../src/tools/preview-ui.js";

const mode = z.enum(["scene", "solid", "matcap", "wireframe", "solid_wire"]);
const input = z.strictObject({
  view_mode: mode,
  view: z.enum(["camera", "iso"]),
  focus_names: z.array(z.enum(["V6 Fixture"])).min(1).max(1).optional(),
  camera_name: z.enum(["V6 Camera"]).optional(),
  width: z.number().int().min(512).max(512).optional(),
  height: z.number().int().min(512).max(512).optional(),
  samples: z.number().int().min(16).max(16).optional(),
  format: z.enum(["png"]).optional()
}).superRefine((args, context) => {
  const valid = args.view_mode === "scene"
    ? args.view === "camera" && args.camera_name === "V6 Camera" && args.focus_names === undefined
    : args.view === "iso" && args.camera_name === undefined && args.focus_names !== undefined;
  if (!valid) context.addIssue({ code: "custom", path: ["view"], message: "Use the fixture camera for scene or iso with V6 Fixture for modeling views." });
});

const { config } = await resolveEntryConfig(process.env);
if (!config.previewUi || config.blenderBridgeUrl.origin !== "http://127.0.0.1:18766") {
  throw new Error("V6 can only serve its own opted-in isolated bridge.");
}
const logger = createLogger("warn");
const clientOptions = {
  bridgeUrl: config.blenderBridgeUrl, token: config.blenderBridgeToken,
  commandTimeoutMs: 12000, renderTimeoutMs: 35000, logger
};
class CaptureClient extends BlenderBridgeClient {
  constructor(private readonly viewMode: z.infer<typeof mode>) { super(clientOptions); }
  override call(operation: BridgeOperation, args: unknown, options: BridgeCallOptions) {
    return super.call(operation, { ...(args as Record<string, unknown>), camera_name: "V6 captured " + this.viewMode }, options);
  }
}

const server = new McpServer({ name: "blender-h8-v6-prototype", version: "0.1.0" });
const html = readFileSync(new URL("../../dist/ui/preview.html", import.meta.url), "utf8");
server.registerResource("blender-preview", PREVIEW_URI, { mimeType: PREVIEW_MIME }, (uri) => ({
  contents: [{ uri: uri.href, mimeType: PREVIEW_MIME, text: html,
    _meta: { ui: { prefersBorder: true, csp: { connectDomains: [], resourceDomains: [] } } } }]
}));
server.registerTool(previewUiTool.name, {
  title: "Show V6 Fixture Preview",
  description: "Return one verified GUI-timer capture of the isolated V6 fixture. Use camera with V6 Camera for scene and iso with V6 Fixture for the modeling modes.",
  inputSchema: input,
  outputSchema: previewUiTool.outputSchema,
  annotations: previewUiTool.annotations,
  ...(previewUiTool.meta ? { _meta: previewUiTool.meta } : {})
}, (args, { signal }) => {
  const parsed = input.safeParse(args);
  if (!parsed.success) return previewFailure("VALIDATION_ERROR");
  const { view_mode, width = 512, height = 512, samples = 16, format = "png" } = parsed.data;
  return makePreviewUiHandler(new CaptureClient(view_mode), {
    commandTimeoutMs: 12000, renderTimeoutMs: 35000
  })({ width, height, samples, format }, { signal });
});
await server.connect(new StdioServerTransport());
