import { commonOutputSchema, createLightSchema, updateLightSchema } from "../bridge/schemas.js";
import { textFromObject, writeAnnotations, type ToolDefinition } from "./common.js";

import * as h10 from "../bridge/h10.js";

export const lightTools: ToolDefinition[] = [
  {
    name: "blender_manage_lighting",
    operation: "manage_lighting",
    title: "Manage lighting",
    description: "Get revision before writing. Manage light rigs, flags, linking and reversible ray visibility.",
    inputSchema: h10.manage_lighting, outputSchema: commonOutputSchema, annotations: writeAnnotations,
    readOnly: false, text: () => "Lighting operation processed."
  },
  {
    name: "blender_manage_atmosphere",
    operation: "manage_atmosphere",
    title: "Manage atmosphere",
    description: "Get revision before writing. Manage sky, environment images, haze and local volumes.",
    inputSchema: h10.manage_atmosphere, outputSchema: commonOutputSchema, annotations: writeAnnotations,
    readOnly: false, text: () => "Lighting operation processed."
  },
  {
    name: "blender_configure_compositor",
    operation: "configure_compositor",
    title: "Configure compositor",
    description: "Get revision before writing. Manage owned Glare effects independently for preview and render.",
    inputSchema: h10.configure_compositor, outputSchema: commonOutputSchema, annotations: writeAnnotations,
    readOnly: false, text: () => "Lighting operation processed."
  },
  {
    name: "blender_create_light",
    title: "Create Blender Light",
    description: "Create a point, sun, spot, or area light with bounded transform and light settings.",
    operation: "create_light",
    inputSchema: createLightSchema,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: (result) => textFromObject("Light created", result)
  },
  {
    name: "blender_update_light",
    title: "Update Blender Light",
    description: "Update transform and typed light settings for one exact Blender light object.",
    operation: "update_light",
    inputSchema: updateLightSchema,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "Light updated."
  }
];
