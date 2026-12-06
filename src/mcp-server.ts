import { createSdkServer, type McpStdioServer } from "./sdk/adapter.js";
import type { BlenderBridgeClient } from "./bridge/client.js";
import type { AppConfig } from "./config.js";
import { getPackageVersion } from "./package-info.js";
import { registerTools } from "./tools/register-tools.js";
import { readFileSync } from "node:fs";
import { ConfigError } from "./errors.js";
import { PREVIEW_MIME, PREVIEW_URI } from "./tools/preview-ui.js";

export const SERVER_INSTRUCTIONS = [
  "Inspect the Blender scene before making changes.",
  "Use exact Blender object names returned by inspection tools.",
  "Prefer bounded tools and typed fields over broad edits.",
  "Render previews after meaningful visual changes when useful.",
  "Save only when explicitly asked by the user.",
  "Never infer that a change succeeded without a successful tool result.",
  "Avoid deletion unless the user clearly asks for it."
].join(" ");

export const createMcpServer = (client: BlenderBridgeClient, config: AppConfig): McpStdioServer => {
  const server = createSdkServer(getPackageVersion(), "Connects MCP clients to Blender through a local bridge.", SERVER_INSTRUCTIONS);
  registerTools(server, client, config);
  if (config.previewUi) {
    let html: string;
    try {
      html = readFileSync(new URL("../dist/ui/preview.html", import.meta.url), "utf8");
    } catch {
      throw new ConfigError("Preview UI bundle is missing.", "preview_bundle_missing", "BLENDER_PREVIEW_UI");
    }
    server.registerPreview(PREVIEW_URI, PREVIEW_MIME, html);
  }
  return server;
};
