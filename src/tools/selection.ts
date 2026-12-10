import { z } from "zod";
import { H8_FIELDS } from "../bridge/h8-fields.js";
import { publicSelectionSchema, tagName } from "../bridge/selection.js";
import { commonOutputSchema, nameSchema } from "../bridge/schemas.js";
import { readOnlyAnnotations, writeAnnotations, textFromObject, type ToolDefinition } from "./common.js";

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

const revision = z.string().regex(/^[0-9a-f]{64}$/);

export const tagElements: ToolDefinition = {
  name: "blender_tag_elements",
  operation: "tag_elements",
  title: "Tag mesh elements",
  description: "Set, extend or subtract a named mesh tag using a bounded selection. Requires current geometry and tag revisions plus the bridge session and an operation ID. Tags are boolean attributes and do not change the mesh geometry.",
  inputSchema: z.strictObject({
    name: nameSchema,
    selection: publicSelectionSchema,
    tag: tagName,
    tag_action: z.enum(["set", "add", "remove"]),
    expected_mesh_revision: revision,
    expected_tag_revision: revision,
    expected_object_revision: revision.optional(),
    expected_selection_digest: revision.optional(),
    operation_id: z.string().min(1).max(H8_FIELDS.MAX_OPERATION_ID).regex(/^[A-Za-z0-9_-]+$/),
    expected_session_id: z.uuid()
  }),
  outputSchema: commonOutputSchema,
  annotations: writeAnnotations,
  readOnly: false,
  text: result => textFromObject("Updated mesh tag", result)
};
