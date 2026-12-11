import { createText, importSvg } from "../bridge/typography-schemas.js";
import { commonOutputSchema } from "../bridge/schemas.js";
import { textFromObject, writeAnnotations, type ToolDefinition } from "./common.js";

export const typographyTools: ToolDefinition[] = [
  {
    name: "blender_create_text", operation: "create_text", title: "Create lettering",
    description: "Create editable text or welded mesh lettering. Size, fit width, extrusion and bevel are in meters. Use Bfont or a static TTF/OTF under project fonts. Return the new object and revision.",
    inputSchema: createText, outputSchema: commonOutputSchema,
    annotations: writeAnnotations, readOnly: false, text: result => textFromObject("Lettering created", result)
  },
  {
    name: "blender_import_svg", operation: "import_svg", title: "Import bounded SVG",
    description: "Import validated vector outlines from the project svg directory as curves or meshes. Optional width, extrusion and bevel in meters. No strokes, CSS or references.",
    inputSchema: importSvg, outputSchema: commonOutputSchema,
    annotations: writeAnnotations, readOnly: false, text: result => textFromObject("SVG imported", result)
  }
];
