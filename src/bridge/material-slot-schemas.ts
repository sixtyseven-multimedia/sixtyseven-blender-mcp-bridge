import { z } from "zod";
import { materialNameSchema, objectNameSchema } from "./schemas.js";
import { tagName } from "./selection.js";

const digest = z.string().regex(/^[0-9a-f]{64}$/);
const index = z.number().int().min(0).max(32766);
const target = z.strictObject({
  object_name: objectNameSchema,
  expected_slots_revision: digest,
  expected_mesh_revision: digest.optional()
});
const actions = {
  list: { required: ["object_name"], optional: [] },
  add_slot: { required: ["object_name", "expected_slots_revision"], optional: ["material_name"] },
  remove_slot: { required: ["object_name", "expected_slots_revision", "slot_index"], optional: ["replacement_index", "expected_mesh_revision"] },
  move_slot: { required: ["object_name", "expected_slots_revision", "slot_index", "to_index"], optional: ["expected_mesh_revision"] },
  set_link: { required: ["object_name", "expected_slots_revision", "slot_index", "link"], optional: [] },
  assign: { required: ["object_name", "expected_slots_revision", "slot_index", "material_name"], optional: [] },
  assign_faces: { required: ["object_name", "expected_slots_revision", "slot_index", "face_tag", "expected_mesh_revision", "expected_tag_revision"], optional: [] },
  remap: { required: ["material_name", "replacement_material_name", "targets"], optional: [] },
  copy_from: { required: ["source_name", "expected_slots_revision", "targets"], optional: [] }
} as const;

export const manageMaterialSlots = z.strictObject({
  action: z.enum(Object.keys(actions) as Array<keyof typeof actions>),
  object_name: objectNameSchema.optional(),
  material_name: materialNameSchema.optional(),
  replacement_material_name: materialNameSchema.optional(),
  source_name: objectNameSchema.optional(),
  expected_slots_revision: digest.optional(),
  expected_mesh_revision: digest.optional(),
  expected_tag_revision: digest.optional(),
  face_tag: tagName.optional(),
  slot_index: index.optional(),
  replacement_index: index.optional(),
  to_index: index.optional(),
  link: z.enum(["DATA","OBJECT"]).optional(),
  targets: z.array(target).min(1).max(64).optional(),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional(),
  expected_session_id: z.string().uuid().optional(),
  allow_shared: z.boolean().optional()
}).superRefine((args, ctx) => {
  const shape = actions[args.action];
  const required = [...shape.required];
  const optional = [...shape.optional];
  const allowed = new Set<string>(["action", ...required, ...optional]);
  const reject = (path: string, message: string) => ctx.addIssue({ code: "custom", path: [path], message });
  for (const field of required) {
    if (!(field in args)) reject(field, "Field is required for this slot action.");
  }
  if (args.action !== "list") {
    for (const field of ["operation_id", "expected_session_id"]) {
      allowed.add(field);
      if (!(field in args)) reject(field, "Field is required for slot changes.");
    }
    allowed.add("allow_shared");
  }
  for (const field of Object.keys(args)) {
    if (!allowed.has(field)) reject(field, "Field is unavailable for this slot action.");
  }
  if (args.targets) {
    if (new Set(args.targets.map(item => item.object_name)).size !== args.targets.length ||
      (args.action === "remap" && args.targets.some(item => item.expected_mesh_revision !== undefined))) {
      reject("targets", "Provide distinct targets with revisions appropriate to this action.");
    }
  }
});
