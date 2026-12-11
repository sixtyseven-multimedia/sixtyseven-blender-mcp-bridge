import { z } from "zod";
import { operationBinding } from "../bridge/modeling-session.js";
import { publicSelectionSchema } from "../bridge/selection.js";
import { commonOutputSchema, nameSchema, vector3Schema } from "../bridge/schemas.js";
import { textFromObject, writeAnnotations, type ToolDefinition } from "./common.js";

const revision = z.string().regex(/^[0-9a-f]{64}$/);
const shared = { step_id: z.string().regex(/^[A-Za-z0-9_-]{1,32}$/), selection: publicSelectionSchema };
const distance = z.number().min(0.00000001).max(100);
const angle = z.number().min(0).max(180);
const slot = z.number().int().min(0).max(32767);
const quad = z.enum(["beauty", "fixed", "alternate", "shortest", "longest"]);
const ngon = z.enum(["beauty", "ear_clip"]);
const kinds = ["delete","dissolve","merge_by_distance","merge_to","split","separate","separate_loose","triangulate","join_triangles","recalculate_normals","flip_normals","shade","mark","assign_material_slot","remove_degenerate","remove_loose"] as const;
const domain = {"delete":"all","dissolve":"all","merge_by_distance":"vertices","merge_to":"vertices","split":"faces","separate":"vertices","separate_loose":"vertices","triangulate":"faces","join_triangles":"faces","recalculate_normals":"faces","flip_normals":"faces","shade":"faces","mark":"edges","assign_material_slot":"faces","remove_degenerate":"edges","remove_loose":"all"} as const;
const lossy = new Set(["delete", "dissolve", "merge_by_distance", "merge_to", "join_triangles", "remove_degenerate", "remove_loose"]);
const parameters = z.discriminatedUnion("type", [
  z.strictObject({ type: z.literal("delete") }),
  z.strictObject({ type: z.literal("dissolve") }),
  z.strictObject({ type: z.literal("merge_by_distance"), distance: distance.default(0.0001) }),
  z.strictObject({ type: z.literal("merge_to"), point: vector3Schema }),
  z.strictObject({ type: z.literal("split") }),
  z.strictObject({ type: z.literal("separate") }),
  z.strictObject({ type: z.literal("separate_loose") }),
  z.strictObject({ type: z.literal("triangulate"), quad_method: quad.default("beauty"), ngon_method: ngon.default("beauty") }),
  z.strictObject({ type: z.literal("join_triangles"), angle: angle.default(40) }),
  z.strictObject({ type: z.literal("recalculate_normals") }),
  z.strictObject({ type: z.literal("flip_normals") }),
  z.strictObject({ type: z.literal("shade"), smooth: z.boolean().default(true) }),
  z.strictObject({ type: z.literal("mark"), sharp: z.boolean().optional(), seam: z.boolean().optional() }),
  z.strictObject({ type: z.literal("assign_material_slot"), slot_index: slot }),
  z.strictObject({ type: z.literal("remove_degenerate"), distance: distance.default(0.0001) }),
  z.strictObject({ type: z.literal("remove_loose") }),
]);

const step = z.strictObject({
  ...shared, type: z.enum(kinds), point: vector3Schema.optional(),
  distance: distance.optional(), quad_method: quad.optional(), ngon_method: ngon.optional(),
  angle: angle.optional(), smooth: z.boolean().optional(), sharp: z.boolean().optional(),
  seam: z.boolean().optional(), slot_index: slot.optional()
}).superRefine((value, ctx) => {
  const supplied = Object.fromEntries(Object.entries(value).filter(([key]) => !Object.hasOwn(shared, key)));
  if (!parameters.safeParse(supplied).success || (domain[value.type] !== "all" && value.selection.domain !== domain[value.type])) {
    ctx.addIssue({ code: "custom", message: "Use the selection domain and parameters required by the step type." });
  }
  if (value.type === "mark" && value.seam === undefined && value.sharp === undefined) {
    ctx.addIssue({ code: "custom", message: "Specify a seam or sharp-edge update." });
  }
});

export const cleanupSchema = z.strictObject({
  ...operationBinding,
  name: nameSchema, new_name: nameSchema.optional(), expected_mesh_revision: revision,
  expected_object_revision: revision.optional(), expected_tag_revision: revision.optional(),
  expected_selection_digest: revision.optional(), retire_source: z.boolean().default(false),
  allow_data_loss: z.boolean().default(false), steps: z.array(step).min(1).max(16)
}).refine(value => value.allow_data_loss || value.steps.every(row => !lossy.has(row.type)), {
  path: ["allow_data_loss"], message: "Potentially lossy steps require explicit consent."
});

export const cleanupTool: ToolDefinition = {
  name: "blender_mesh_cleanup", title: "Clean up or separate a mesh variant",
  description: "Apply up to sixteen cleanup steps in one transaction on a detached mesh. Explicitly allow potentially lossy edits. Separation publishes complete connected components as new objects with their revisions.",
  operation: "mesh_cleanup", inputSchema: cleanupSchema, outputSchema: commonOutputSchema,
  annotations: writeAnnotations, readOnly: false,
  text: result => textFromObject("Cleaned mesh variant", result)
};
