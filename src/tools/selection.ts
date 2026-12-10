import { z } from "zod";
import { publicSelectionSchema } from "../bridge/selection.js";
import { commonOutputSchema, nameSchema } from "../bridge/schemas.js";
import { readOnlyAnnotations, textFromObject, type ToolDefinition } from "./common.js";

export const selectElements: ToolDefinition = {
  name: "blender_select_elements",
  operation: "select_elements",
  title: "Select mesh elements",
  description: "Read a revision-bound page of mesh element indices using geometric and topological criteria. Reports bounds, connected groups, resolved tolerances and orientation limits. The scene selection stays unchanged. Use object coordinates unless world space is needed.",
  inputSchema: z.strictObject({
    name: nameSchema,
    selection: publicSelectionSchema,
    offset: z.number().int().nonnegative().default(0),
    limit: z.number().int().min(1).max(4096).default(4096)
  }),
  outputSchema: commonOutputSchema,
  annotations: readOnlyAnnotations,
  readOnly: true,
  text: result => textFromObject("Selected mesh elements", result)
};
