import { z } from "zod";
import { operationBinding } from "../bridge/modeling-session.js";
import { selectionSchema, tagName } from "../bridge/selection.js";
import { commonOutputSchema, nameSchema, vector3Schema as vector } from "../bridge/schemas.js";
import { textFromObject, writeAnnotations, type ToolDefinition } from "./common.js";

const revision = z.string().regex(/^[0-9a-f]{64}$/);
const roles = z.enum(["cap", "side", "rim_edges", "inner", "ring", "new_faces", "boundary_edges",
  "new_edges", "new_vertices", "end", "affected"]);
const shared = {
  step_id: z.string().regex(/^[A-Za-z0-9_-]{1,32}$/), selection: selectionSchema,
  tag_result: z.array(z.strictObject({ role: roles, tag: tagName })).min(1).max(8).optional()
};
const amount = z.number().min(-10_000).max(10_000);
const positive = z.number().min(0.000001).max(100);
const tolerance = z.number().min(0.00000001).max(0.1);
const angle = z.number().min(-360).max(360);
const cuts = z.number().int().min(1).max(8);
const sides = z.number().int().min(0).max(2048);
const segments = z.number().int().min(1).max(64);
const axis = vector.refine(values => values.some(component => Math.abs(component) > 1e-8));
const kinds = ["extrude","inset","loop_cut","subdivide","offset_loops","bisect","spin","bridge","fill","grid_fill","fill_holes","duplicate","mirror"] as const;
const domain = {"extrude":"faces","inset":"faces","loop_cut":"edges","subdivide":"edges","offset_loops":"edges","bisect":"faces","spin":"edges","bridge":"edges","fill":"edges","grid_fill":"edges","fill_holes":"edges","duplicate":"faces","mirror":"faces"} as const;
const parameters = z.discriminatedUnion("type", [
  z.strictObject({ type: z.literal("extrude"), delta: vector }),
  z.strictObject({ type: z.literal("inset"), thickness: positive, depth: amount.default(0) }),
  z.strictObject({ type: z.literal("loop_cut"), cuts: cuts.default(1) }),
  z.strictObject({ type: z.literal("subdivide"), cuts: cuts.default(1) }),
  z.strictObject({ type: z.literal("offset_loops"), thickness: positive, outset: z.boolean().default(false) }),
  z.strictObject({ type: z.literal("bisect"), plane_point: vector, plane_normal: axis, tolerance: tolerance.default(0.000001), clear_outer: z.boolean().default(false), clear_inner: z.boolean().default(false) }),
  z.strictObject({ type: z.literal("spin"), center: vector, axis: axis, angle_deg: angle.default(360), segments: segments.default(16) }),
  z.strictObject({ type: z.literal("bridge") }),
  z.strictObject({ type: z.literal("fill") }),
  z.strictObject({ type: z.literal("grid_fill") }),
  z.strictObject({ type: z.literal("fill_holes"), max_sides: sides.default(0) }),
  z.strictObject({ type: z.literal("duplicate"), delta: vector.default([0, 0, 0]) }),
  z.strictObject({ type: z.literal("mirror"), axis: z.enum(["x", "y", "z"]), origin: amount.default(0) }),
]);

const step = z.strictObject({
  ...shared, type: z.enum(kinds),
  delta: vector.optional(), plane_point: vector.optional(), plane_normal: vector.optional(),
  center: vector.optional(), axis: z.union([vector, z.enum(["x", "y", "z"])]).optional(),
  thickness: positive.optional(), depth: amount.optional(), origin: amount.optional(),
  tolerance: tolerance.optional(), angle_deg: angle.optional(), segments: segments.optional(), cuts: cuts.optional(),
  max_sides: sides.optional(), clear_outer: z.boolean().optional(), clear_inner: z.boolean().optional(),
  outset: z.boolean().optional()
}).superRefine((value, ctx) => {
  const supplied = Object.fromEntries(Object.entries(value).filter(([key]) => !Object.hasOwn(shared, key)));
  if (!parameters.safeParse(supplied).success || value.selection.domain !== domain[value.type]) {
    ctx.addIssue({ code: "custom", message: "Use the selection domain and parameters required by the step type." });
  }
  if (value.type === "loop_cut" && !value.selection.criteria.some(item => item.by === "ring" || item.by === "role")) {
    ctx.addIssue({ code: "custom", message: "Use a ring selection or a previous edge role for loop cuts." });
  }
  if (value.clear_outer && value.clear_inner) {
    ctx.addIssue({ code: "custom", message: "Choose at most one side of the bisect plane to clear." });
  }
  if (value.type === "spin" && Math.abs(value.angle_deg ?? 360) <= 0.000001) {
    ctx.addIssue({ code: "custom", message: "Spin requires a nonzero angle." });
  }
});

export const constructSchema = z.strictObject({
  ...operationBinding,
  name: nameSchema, new_name: nameSchema.optional(), expected_mesh_revision: revision,
  expected_object_revision: revision.optional(), expected_tag_revision: revision.optional(),
  expected_selection_digest: revision.optional(), retire_source: z.boolean().default(false),
  steps: z.array(step).min(1).max(16)
});

export const constructTool: ToolDefinition = {
  name: "blender_mesh_construct", title: "Construct mesh topology in an atomic batch",
  description: "Apply up to sixteen bounded construction steps to a mesh variant. Use face selections for extrusion and inset, edge selections for wire and loop operations, and role selections to reuse geometry made in the current call.",
  operation: "mesh_construct", inputSchema: constructSchema,
  outputSchema: commonOutputSchema, annotations: writeAnnotations, readOnly: false,
  text: result => textFromObject("Constructed mesh variant", result)
};
