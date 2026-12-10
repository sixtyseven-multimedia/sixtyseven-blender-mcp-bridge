import { z } from "zod";
import { operationBinding } from "../bridge/modeling-session.js";
import { selectionSchema } from "../bridge/selection.js";
import { commonOutputSchema, nameSchema } from "../bridge/schemas.js";
import { textFromObject, writeAnnotations, type ToolDefinition } from "./common.js";

const coordinate = z.number().min(-1_000_000).max(1_000_000);
const vector = z.tuple([coordinate, coordinate, coordinate]);
const positive = z.number().min(0.000001).max(1_000_000);
const revision = z.string().regex(/^[0-9a-f]{64}$/);
const shared = {
  step_id: z.string().regex(/^[A-Za-z0-9_-]{1,32}$/),
  selection: selectionSchema.extend({ domain: z.literal("vertices") }),
  space: z.enum(["object", "world"]).optional(),
  pivot: z.enum(["origin", "selection_center", "bounds_center", "point"]).default("selection_center"),
  pivot_point: vector.optional()
};
const falloff = z.strictObject({
  center: vector,
  radius: positive,
  curve: z.enum(["linear", "smooth", "constant"]).default("smooth"),
  connected_only: z.boolean().default(false)
}).optional();


const parameters = z.discriminatedUnion("type", [
  z.strictObject({ type: z.literal("translate"), delta: vector, falloff }),
  z.strictObject({ type: z.literal("rotate"), axis: vector, angle_deg: z.number().min(-360).max(360), falloff }),
  z.strictObject({ type: z.literal("scale"), factor: vector, falloff }),
  z.strictObject({ type: z.literal("shrink_fatten"), distance: z.number().min(-10_000).max(10_000), falloff }),
  z.strictObject({ type: z.literal("slide"), axis: vector, factor: z.number().min(-1).max(1) }),
  z.strictObject({ type: z.literal("smooth"), strength: z.number().min(0).max(1), falloff }),
  z.strictObject({ type: z.literal("relax"), strength: z.number().min(0).max(1) }),
  z.strictObject({ type: z.literal("circularize"), axis: vector, radius: positive.optional() }),
  z.strictObject({ type: z.literal("flatten"), axis: vector }),
  z.strictObject({ type: z.literal("space_evenly") }),
  z.strictObject({ type: z.literal("snap_to"), axis: vector, spacing: positive.optional() })
]);
const step = z.strictObject({
  ...shared,
  type: z.enum(["translate", "rotate", "scale", "shrink_fatten", "slide", "smooth", "relax", "circularize", "flatten", "space_evenly", "snap_to"]),
  delta: vector.optional(),
  axis: vector.optional(),
  angle_deg: z.number().min(-360).max(360).optional(),
  factor: z.union([vector, z.number().min(-1).max(1)]).optional(),
  distance: z.number().min(-10_000).max(10_000).optional(),
  strength: z.number().min(0).max(1).optional(),
  radius: positive.optional(),
  spacing: positive.optional(),
  falloff
}).superRefine((value, ctx) => {
  if ((value.pivot === "point") !== (value.pivot_point !== undefined)) {
    ctx.addIssue({ code: "custom", path: ["pivot_point"], message: "Supply pivot_point only with the point pivot." });
  }
  const supplied = Object.fromEntries(Object.entries(value).filter(([key]) => !Object.hasOwn(shared, key)));
  const parsed = parameters.safeParse(supplied);
  if (!parsed.success) {
    ctx.addIssue({ code: "custom", message: "Supply only the parameters required or permitted by the step type." });
  }
});

export const deformSchema = z.strictObject({
  ...operationBinding,
  name: nameSchema,
  new_name: nameSchema.optional(),
  expected_mesh_revision: revision,
  expected_object_revision: revision.optional(),
  expected_tag_revision: revision.optional(),
  expected_selection_digest: revision.optional(),
  retire_source: z.boolean().default(false),
  steps: z.array(step).min(1).max(16)
});

export const deformTool: ToolDefinition = {
  name: "blender_mesh_deform",
  title: "Deform mesh vertices",
  description: "Apply one to sixteen bounded position edits to a detached mesh variant. Selections may refer to affected vertices from earlier steps in this call. World operations require an object revision. Topology stays unchanged.",
  operation: "mesh_deform",
  inputSchema: deformSchema,
  outputSchema: commonOutputSchema,
  annotations: writeAnnotations,
  readOnly: false,
  text: result => textFromObject("Deformed mesh variant", result)
};
