import { z } from "zod";
import { commonOutputSchema, materialNameSchema } from "./schemas.js";

const nodeName = z.string().regex(/^[A-Za-z][A-Za-z0-9_ .-]{0,62}$/);
const token = z.string().min(1).max(128).refine(value => !value.includes("\0"));
const text = z.string().regex(/^[A-Za-z0-9_ .-]{0,63}$/);
const number = z.number();
const vec = (length: number) => z.array(number).length(length);
const color = z.array(number).min(3).max(4);
const graphRevision = z.string().regex(/^g2:[0-9a-f]{64}$/);

function oneValue(keys: readonly string[], entry: object, ctx: z.RefinementCtx): void {
  if (Object.keys(entry).filter(key => keys.includes(key)).length !== 1) {
    ctx.addIssue({ code: "custom", message: "Specify exactly one typed value." });
  }
}

const property = z.strictObject({
  name: token, choice: token.optional(), number: number.optional(), boolean: z.boolean().optional(), text: text.optional()
}).superRefine((entry, ctx) => oneValue(["choice", "number", "boolean", "text"], entry, ctx));
const value = z.strictObject({
  socket: token, number: number.optional(), vector: vec(3).optional(), color: color.optional(),
  boolean: z.boolean().optional(), text: text.optional(), image_name: materialNameSchema.optional()
}).superRefine((entry, ctx) => oneValue(["number", "vector", "color", "boolean", "text", "image_name"], entry, ctx));

const operations = {
  add_node: { required: ["node", "type"], optional: ["if_exists", "group_name", "label", "location", "parent", "mute", "props", "values"] },
  set_node: { required: ["node"], optional: ["group_name", "label", "location", "parent", "mute", "props"] },
  set_values: { required: ["node", "values"], optional: [] },
  link: { required: ["from_node", "from_socket", "to_node", "to_socket"], optional: ["replace"] },
  unlink: { required: ["from_node", "from_socket", "to_node", "to_socket"], optional: [] },
  remove_node: { required: ["node"], optional: [] },
  set_ramp: { required: ["node", "ramp_elements"], optional: ["ramp_interpolation"] },
  set_curve: { required: ["node", "curve_points"], optional: [] },
  set_interface: { required: ["interface_items"], optional: [] },
  set_frame: { required: ["node"], optional: ["label", "location", "parent", "mute"] }
} as const;

const operation = z.strictObject({
  op: z.enum(Object.keys(operations) as Array<keyof typeof operations>),
  node: nodeName.optional(), type: token.optional(), if_exists: z.enum(["reuse", "error"]).optional(),
  group_name: materialNameSchema.describe("Exact Blender shader node group name.").optional(), label: text.optional(), location: vec(2).optional(),
  parent: z.string().regex(/^(?:[A-Za-z][A-Za-z0-9_ .-]{0,62})?$/).describe("Use an empty string to clear the parent.").optional(), mute: z.boolean().optional(),
  props: z.array(property).min(1).max(16).optional(), values: z.array(value).min(1).max(48).optional(),
  from_node: nodeName.optional(), to_node: nodeName.optional(), from_socket: token.optional(), to_socket: token.optional(),
  replace: z.boolean().optional(),
  ramp_interpolation: z.enum(["CONSTANT", "LINEAR", "EASE", "CARDINAL", "B_SPLINE"]).optional(),
  ramp_elements: z.array(z.strictObject({ position: number.min(0).max(1), color: vec(4) })).min(2).max(32).optional(),
  curve_points: z.array(z.strictObject({ x: number.min(0).max(1), y: number.min(0).max(1) })).min(2).max(32).optional(),
  interface_items: z.array(z.strictObject({
    name: text.min(1), in_out: z.enum(["input", "output"]),
    socket_type: z.enum(["float", "integer", "boolean", "vector", "color", "shader", "string"]),
    default_number: number.optional(), minimum: number.optional(), maximum: number.optional()
  })).max(64).optional()
}).superRefine((entry, ctx) => {
  const shape = operations[entry.op];
  const required: readonly string[] = shape.required;
  const allowed: readonly string[] = [...required, ...shape.optional, "op"];
  for (const key of required) {
    if (!(key in entry)) ctx.addIssue({ code: "custom", path: [key], message: "Required for this operation." });
  }
  for (const key of Object.keys(entry)) {
    if (!allowed.includes(key)) ctx.addIssue({ code: "custom", path: [key], message: "Not valid for this operation." });
  }
});

export const shaderGraphPatch = z.strictObject({
  target_kind: z.enum(["material", "node_group", "world"]),
  target_name: materialNameSchema.optional(),
  expected_revision: graphRevision.optional(),
  validate_only: z.boolean().default(false),
  create_if_missing: z.boolean().default(false),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional(),
  expected_session_id: z.string().uuid().optional(),
  ops: z.array(operation).min(1).max(128).describe(
    Object.entries(operations).map(([op, fields]) =>
      `Variants(op=${op}): required ${fields.required.join(", ") || "none"}; optional ${fields.optional.join(", ") || "none"}.`
    ).join(" ")
  )
}).superRefine((patch, ctx) => {
  const fail = (field: string, message: string) => ctx.addIssue({ code: "custom", path: [field], message });
  if (patch.target_kind !== "world" && !patch.target_name) fail("target_name", "Name the material or shader group.");
  if (patch.target_kind === "world" && patch.create_if_missing) fail("create_if_missing", "Worlds must already exist.");
  if (!patch.create_if_missing && !patch.expected_revision) fail("expected_revision", "Read the current graph revision first.");
  if (Boolean(patch.operation_id) !== Boolean(patch.expected_session_id) || (!patch.validate_only && !patch.operation_id)) {
    fail("operation_id", "Supply the operation and session IDs together for a write.");
  }
  if (Buffer.byteLength(JSON.stringify(patch)) > 262144) fail("ops", "Graph patch exceeds 256 KiB.");
});

export const shaderGraphPatchOutput = commonOutputSchema.extend({
  result: z.object({
    target: z.object({ kind: z.enum(["material", "node_group", "world"]), name: z.string() }),
    revision_before: graphRevision,
    revision_after: graphRevision,
    changed: z.boolean(),
    applied_ops: z.number().int().min(1).max(128),
    created_nodes: z.array(z.string()).max(128),
    removed_nodes: z.array(z.string()).max(128),
    warnings: z.array(z.string()),
    validation: z.object({ ok: z.boolean(), issues: z.array(z.object({
      rule: z.string(), severity: z.enum(["error", "warning", "info"]), message: z.string(),
      node: z.string().optional(), socket: z.string().optional()
    })) }),
    readback: z.object({
      nodes: z.array(z.object({ name: z.string(), type: z.string() })).max(16),
      links: z.number().int().min(0).max(1024)
    }),
    dry_run: z.boolean()
  }).optional()
});
