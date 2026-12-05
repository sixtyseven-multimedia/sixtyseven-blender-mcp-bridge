import type { McpServer, ToolCallback } from "@modelcontextprotocol/sdk/server/mcp.js";
import type { BlenderBridgeClient } from "../bridge/client.js";
import type { AppConfig } from "../config.js";
import { cameraTools } from "./camera.js";
import { fileTools } from "./files.js";
import { lightTools } from "./lights.js";
import { materialTools } from "./materials.js";
import { formTools } from "./forms.js";
import { curveTools } from "./curves.js";
import { meshTools } from "./mesh.js";
import { objectTools } from "./objects.js";
import { renderTools } from "./render.js";
import { sceneTools } from "./scene.js";
import { makeToolHandler, type ToolDefinition } from "./common.js";
import { statusTools } from "./status.js";
import { inputForRegistration } from "./input-publication.js";
import { makePreviewUiHandler, previewUiTool } from "./preview-ui.js";

export const TOOL_DEFINITIONS: ToolDefinition[] = [
  ...statusTools,
  ...objectTools,
  ...meshTools,
  ...curveTools,
  ...formTools,
  ...materialTools,
  ...lightTools,
  ...cameraTools,
  ...sceneTools,
  ...renderTools,
  ...fileTools
];

export const effectiveTools = (config: AppConfig): ToolDefinition[] => [
  ...TOOL_DEFINITIONS, ...(config.previewUi ? [previewUiTool] : [])
];

export const registerTools = (server: McpServer, client: BlenderBridgeClient, config: AppConfig): void => {
  for (const definition of effectiveTools(config)) {
    const factory = definition.name === previewUiTool.name ? makePreviewUiHandler.bind(null, client) :
      makeToolHandler.bind(null, definition, client);
    const handler = factory({
      commandTimeoutMs: config.commandTimeoutMs,
      renderTimeoutMs: config.renderTimeoutMs
    }) as ToolCallback<typeof definition.inputSchema>;
    server.registerTool(
      definition.name,
      {
        title: definition.title,
        description: definition.description,
        inputSchema: inputForRegistration(definition.inputSchema, definition.name),
        outputSchema: definition.outputSchema,
        annotations: definition.annotations,
        ...(definition.meta ? { _meta: definition.meta } : {})
      },
      handler
    );
  }
};
