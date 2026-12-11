import { z } from "zod";
import { operationBinding } from "../bridge/modeling-session.js";
import { addModifierSchema, commonOutputSchema, nameSchema } from "../bridge/schemas.js";
import { publicSelectionSchema, tagName } from "../bridge/selection.js";
import { textFromObject, writeAnnotations, type ToolDefinition } from "./common.js";

const revision = z.string().regex(/^[0-9a-f]{64}$/);
const {
  object_name: legacyObjectName,
  modifier_name: legacyModifierName,
  modifier_type: legacyModifierType,
  ...bevelFields
} = addModifierSchema.options[0].shape;
const settings = z.strictObject({
  ...bevelFields,
  segments: z.number().int().min(1).max(32).default(1),
  clamp_overlap: z.boolean().default(true),
  affect: z.enum(["vertices", "edges"]).default("edges")
});

export const bevelSchema = z.strictObject({
  ...settings.shape,
  ...operationBinding,
  name: nameSchema, new_name: nameSchema.optional(), expected_mesh_revision: revision,
  expected_object_revision: revision.optional(), expected_tag_revision: revision.optional(),
  expected_selection_digest: revision.optional(), retire_source: z.boolean().default(false),
  selection: publicSelectionSchema,
  tag_result: z.array(z.strictObject({ role: z.enum(["new_faces", "boundary_edges"]), tag: tagName })).min(1).max(8).optional()
}).superRefine((value, ctx) => {
  const values = Object.fromEntries(Object.entries(value).filter(([key]) => Object.hasOwn(settings.shape, key)));
  const legacy = { object_name: legacyObjectName.parse(value.name), modifier_type: legacyModifierType.value,
    modifier_name: legacyModifierName.parse(undefined), ...values };
  if (!addModifierSchema.safeParse(legacy).success) ctx.addIssue({ code: "custom", message: "Invalid Bevel settings." });
  if (value.selection.domain !== value.affect) {
    ctx.addIssue({ code: "custom", message: "The selection domain must match the Bevel affect mode." });
  }
  if (value.tag_result && (value.profile_points || value.limit_method === "weight")) {
    ctx.addIssue({ code: "custom", message: "Role tagging requires the BMesh path." });
  }
});

export const bevelTool: ToolDefinition = {
  name: "blender_mesh_bevel", title: "Bevel a selected region on a new mesh",
  description: "Bevel selected edges or vertices on a detached mesh variant. Uses BMesh for ordinary profiles and a temporary weighted modifier for custom profiles or authored bevel weights. The source remains intact.",
  operation: "mesh_bevel", inputSchema: bevelSchema, outputSchema: commonOutputSchema,
  annotations: writeAnnotations, readOnly: false,
  text: result => textFromObject("Beveled mesh variant", result)
};
