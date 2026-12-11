import { z } from "zod";
import { materialNameSchema } from "./schemas.js";

const revision = z.string().regex(/^g2:[0-9a-f]{64}$/);
const settings = z.strictObject({
  surface_render_method: z.enum(["DITHERED","BLENDED"]).optional(),
  displacement_method: z.enum(["BUMP","DISPLACEMENT","BOTH"]).optional(),
  thickness_mode: z.enum(["SPHERE","SLAB"]).optional(),
  use_backface_culling: z.boolean().optional(),
  use_backface_culling_shadow: z.boolean().optional(),
  use_transparent_shadow: z.boolean().optional(),
  pass_index: z.number().int().min(0).max(32767).optional(),
  viewport_color: z.array(z.number().min(0).max(1)).length(4).optional()
}).refine(value => Object.keys(value).length > 0, "Specify at least one setting.");

const actions = {
  create_empty: { required: ["material_name"], optional: ["template"] },
  duplicate: { required: ["source_name","new_name","expected_revision"], optional: ["deep"] },
  rename: { required: ["material_name","new_name","expected_revision"], optional: [] },
  delete: { required: ["material_name","expected_revision"], optional: ["dry_run"] },
  set_settings: { required: ["material_name","expected_revision","settings"], optional: [] },
  set_fake_user: { required: ["material_name","expected_revision","fake_user"], optional: [] },
  purge_unused: { required: [], optional: ["dry_run","targets","limit"] }
} as const;

export const manageMaterials = z.strictObject({
  action: z.enum(Object.keys(actions) as Array<keyof typeof actions>),
  material_name: materialNameSchema.optional(), source_name: materialNameSchema.optional(), new_name: materialNameSchema.optional(),
  expected_revision: revision.optional(),
  template: z.enum(["principled","empty"]).optional(),
  deep: z.boolean().optional(), dry_run: z.boolean().optional(),
  fake_user: z.boolean().optional(), settings: settings.optional(),
  targets: z.array(z.strictObject({ material_name: materialNameSchema, expected_revision: revision })).max(32).optional(),
  limit: z.number().int().min(1).max(32).optional(),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional(),
  expected_session_id: z.string().uuid().optional()
}).superRefine((args, ctx) => {
  const shape = actions[args.action];
  const allowed: readonly string[] = ["action","operation_id","expected_session_id",...shape.required,...shape.optional];
  const reject = (path: string, message: string) => ctx.addIssue({ code: "custom", path: [path], message });
  for (const field of shape.required) {
    if (!(field in args)) reject(field, "Field is required for this material action.");
  }
  for (const field of Object.keys(args)) {
    if (!allowed.includes(field)) reject(field, "Field is unavailable for this material action.");
  }
  const dryRun = args.dry_run ?? args.action === "purge_unused";
  if (args.action === "purge_unused") {
    const targets = args.targets ?? [];
    if ((!dryRun && !targets.length) || targets.length > (args.limit ?? 16) ||
      new Set(targets.map(target => target.material_name)).size !== targets.length) {
      reject("targets", "Provide distinct revision-bound targets within the purge limit.");
    }
  }
  if ((args.operation_id === undefined) !== (args.expected_session_id === undefined) ||
    (!dryRun && args.action !== "create_empty" && args.operation_id === undefined)) {
    reject("operation_id", "Supply the operation and session IDs together for this write.");
  }
});
