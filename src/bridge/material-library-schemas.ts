import { z } from "zod";
import { materialNameSchema, objectNameSchema } from "./schemas.js";

const ids = ["operation_id", "expected_session_id"];
const actions = {
  from_texture_set: { required: ["set_key", "name", "real_size_m", "mapping"], optional: ["validate_only", "height", "object_name", ...ids] },
  list: { required: [], optional: ["offset", "limit"] },
  get: { required: ["definition_name"], optional: [] },
  validate: { required: [], optional: ["definition_name", "definition", "params"] },
  save: { required: ids, optional: ["material_name", "definition_name", "definition"] },
  instantiate: { required: ["material_name", ...ids], optional: ["definition_name", "definition", "params", "if_exists", "expected_revision"] },
  export: { required: ["material_name"], optional: ["definition_name"] }
} as const;

export const materialLibrary = z.strictObject({
  action: z.enum(Object.keys(actions) as Array<keyof typeof actions>),
  set_key: z.string().min(1).max(512).optional(),
  name: materialNameSchema.optional(),
  real_size_m: z.array(z.number().min(0.0001).max(10000)).length(2).optional(),
  mapping: z.enum(["box", "uv"]).optional(),
  height: z.enum(["off", "bump"]).optional(),
  validate_only: z.boolean().optional(),
  object_name: objectNameSchema.optional(),
  definition_name: z.string().regex(/^[a-z][a-z0-9_]{0,47}$/).optional(),
  definition: z.string().min(2).max(262144).describe("Inline bridge-material/1 document as UTF-8 JSON text.").optional(),
  params: z.string().min(2).max(16384).describe("Parameter bindings as a UTF-8 JSON object.").optional(),
  material_name: materialNameSchema.optional(),
  if_exists: z.enum(["error", "update", "reuse"]).optional(),
  expected_revision: z.string().regex(/^g2:[0-9a-f]{64}$/).optional(),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional(),
  expected_session_id: z.string().uuid().optional(),
  offset: z.number().int().min(0).max(100000).optional(),
  limit: z.number().int().min(1).max(64).optional()
}).superRefine((args, ctx) => {
  const shape = actions[args.action];
  const allowed = new Set<string>(["action", ...shape.required, ...shape.optional]);
  const reject = (path: string, message: string) => ctx.addIssue({ code: "custom", path: [path], message });
  for (const field of shape.required) {
    if (!(field in args)) reject(field, "Field is required for this library action.");
  }
  for (const field of Object.keys(args)) {
    if (!allowed.has(field)) reject(field, "Field is unavailable for this library action.");
  }
  if (args.action === "from_texture_set" && args.validate_only === false && (!args.operation_id || !args.expected_session_id)) {
    reject("operation_id", "Application requires operation_id and expected_session_id.");
  }
  if ((args.action === "validate" || args.action === "instantiate") && !!args.definition === !!args.definition_name) {
    reject("definition", "Specify either an inline definition or a definition key.");
  }
  if (args.action === "save" && (!!args.definition === !!args.material_name || args.definition && args.definition_name)) {
    reject("definition", "Specify one inline definition or one material to save.");
  }
});
