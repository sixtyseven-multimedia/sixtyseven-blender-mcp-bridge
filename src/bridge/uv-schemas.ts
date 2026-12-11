import { z } from "zod";
import { objectNameSchema as name } from "./schemas.js";
import { tagName } from "./selection.js";

const face = ["face_tag", "expected_tag_revision"];
const actions = {
  list_layers: { required: [], optional: [] },
  analyze: { required: [], optional: ["layer", "texture_size"] },
  add_layer: { required: ["layer"], optional: ["copy_active"] },
  remove_layer: { required: ["layer"], optional: [] },
  rename_layer: { required: ["layer", "new_name"], optional: [] },
  set_active: { required: ["layer"], optional: [] },
  set_render_active: { required: ["layer"], optional: [] },
  project: { required: [], optional: ["layer", "method", "axis", "scale", "rotation_degrees", "offset_uv", ...face] },
  unwrap: { required: [], optional: ["layer", "method", "angle_limit", "margin", "use_seams", ...face] },
  mark_seams: { required: [], optional: ["edge_indices", "angle_limit", "seam", ...face] },
  transform_islands: { required: [], optional: ["layer", "scale", "rotation_degrees", "offset_uv", ...face] },
  pack_islands: { required: [], optional: ["layer", "margin", "rotate", ...face] },
  normalize_density: { required: [], optional: ["layer", ...face] }
} as const;
const digest = z.string().regex(/^[0-9a-f]{64}$/);
const projections = ["box", "cylinder", "sphere", "planar"] as const;
const unwrap = ["angle_based", "conformal", "smart_project"] as const;

export const manageUV = z.strictObject({
  action: z.enum(Object.keys(actions) as Array<keyof typeof actions>),
  object_name: name,
  layer: name.optional(),
  new_name: name.optional(),
  expected_mesh_revision: digest.optional(),
  expected_tag_revision: digest.optional(),
  face_tag: tagName.optional(),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional(),
  expected_session_id: z.string().uuid().optional(),
  allow_shared: z.boolean().optional(),
  method: z.enum([...projections, ...unwrap]).optional(),
  axis: z.enum(["x", "y", "z"]).optional(),
  copy_active: z.boolean().optional(),
  use_seams: z.boolean().optional(),
  seam: z.boolean().optional(),
  rotate: z.boolean().optional(),
  angle_limit: z.number().min(0).max(180).optional(),
  rotation_degrees: z.number().min(-360).max(360).optional(),
  margin: z.number().min(0).max(0.25).optional(),
  scale: z.array(z.number().min(0.001).max(1024)).length(2).optional(),
  offset_uv: z.array(z.number().min(-1024).max(1024)).length(2).optional(),
  texture_size: z.number().int().min(1).max(16384).optional(),
  edge_indices: z.array(z.number().int().min(0).max(499999)).min(1).max(4096).optional()
}).superRefine((args, ctx) => {
  const shape = actions[args.action];
  const required: string[] = [...shape.required];
  const allowed = new Set<string>(["action", "object_name", ...shape.optional]);
  const reject = (path: string, message: string) => ctx.addIssue({ code: "custom", path: [path], message });
  if (args.action !== "list_layers" && args.action !== "analyze") {
    required.push("expected_mesh_revision", "operation_id", "expected_session_id");
    allowed.add("allow_shared");
  }
  for (const field of required) {
    allowed.add(field);
    if (!(field in args)) reject(field, "Field is required for this UV action.");
  }
  for (const field of Object.keys(args)) {
    if (!allowed.has(field)) reject(field, "Field is unavailable for this UV action.");
  }
  if ((args.face_tag === undefined) !== (args.expected_tag_revision === undefined)) {
    reject("expected_tag_revision", "A face tag and its revision must be supplied together.");
  }
  const methods: readonly string[] = args.action === "project" ? projections : unwrap;
  if (args.method && !methods.includes(args.method)) reject("method", "Method is unavailable for this UV action.");
  if (args.edge_indices && (args.face_tag || args.angle_limit !== undefined)) {
    reject("edge_indices", "Supply explicit edges or a tag/angle criterion.");
  }
});
