import { configureRender } from "../bridge/render-configuration-schemas.js";
import { commonOutputSchema, renderPreviewSchema } from "../bridge/schemas.js";
import { readOnlyAnnotations, writeAnnotations, type ToolDefinition } from "./common.js";

export const renderTools: ToolDefinition[] = [
  {
    name: "blender_configure_render",
    operation: "configure_render",
    title: "Configure scene rendering",
    description: "Read a render revision or set bounded engine, color management, sampling, path, lighting and resolution settings on the current scene.",
    inputSchema: configureRender,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "Render configuration processed."
  },
  {
    name: "blender_render_preview",
    title: "Render Blender Preview",
    description: "Render a bounded preview from the active or specified camera and return an MCP image content block plus metadata.",
    operation: "render_preview",
    inputSchema: renderPreviewSchema,
    outputSchema: commonOutputSchema,
    annotations: readOnlyAnnotations,
    readOnly: true,
    timeoutKind: "render",
    text: () => "Preview render completed."
  }
];
