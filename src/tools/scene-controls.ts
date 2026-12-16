import { z } from "zod";
import { commonOutputSchema } from "../bridge/schemas.js";
import { operationBinding } from "../bridge/modeling-session.js";
import { writeAnnotations, type ToolDefinition } from "./common.js";

const binding = { operation_id: operationBinding.operation_id.optional(), expected_session_id: operationBinding.expected_session_id.optional() };
const ref = {
  control_id: z.string().min(6).max(2048).optional(),
  id_type: z.enum(["SCENE", "WORLD", "COLLECTION", "OBJECT", "LIGHT", "CAMERA", "MATERIAL", "NODETREE"]).optional(),
  id_name: z.string().min(1).max(255).optional(),
  path: z.string().min(1).max(512).optional()
};

/** Fields each action accepts; anything else is rejected so a retried call never does more than asked. */
const only = (fields: Record<string, readonly string[]>, needBinding: (action: string) => boolean) =>
  (value: Record<string, unknown>, ctx: z.RefinementCtx) => {
    const action = String(value.action);
    const allowed = new Set(["action", "operation_id", "expected_session_id", ...(fields[action] ?? [])]);
    for (const key of Object.keys(value)) {
      if (value[key] !== undefined && !allowed.has(key)) ctx.addIssue({ code: "custom", path: [key], message: `Not used by ${action}.` });
    }
    if ((value.operation_id === undefined) !== (value.expected_session_id === undefined) ||
        (needBinding(action) && value.operation_id === undefined)) {
      ctx.addIssue({ code: "custom", path: ["operation_id"], message: "Pass operation_id with expected_session_id from blender_get_status." });
    }
    for (const key of fields[action] ?? []) {
      if (key.endsWith("!") && value[key.slice(0, -1)] === undefined) ctx.addIssue({ code: "custom", path: [key.slice(0, -1)], message: `Required by ${action}.` });
    }
  };

/** A control is named by control_id or by the full id_type/id_name/path triple, never by label alone. */
const address = (value: Record<string, unknown>, ctx: z.RefinementCtx) => {
  const triple = [value.id_type, value.id_name, value.path];
  if (value.control_id !== undefined ? triple.some(v => v !== undefined) : triple.some(v => v === undefined)) {
    ctx.addIssue({ code: "custom", path: ["control_id"], message: "Pass control_id or id_type, id_name and path." });
  }
};

const change = z.strictObject({
  ...ref,
  expected_revision: z.string().regex(/^[0-9a-f]{20}$/),
  value: z.number().optional(),
  vector: z.array(z.number()).min(2).max(4).optional(),
  frame: z.int().min(-1048574).max(1048574).optional(),
  interpolation: z.enum(["CONSTANT", "LINEAR", "BEZIER"]).optional(),
  remove: z.boolean().optional()
}).superRefine(address);

const changeFields: Record<string, readonly string[]> = {
  set: ["value", "vector"], reset: [], keyframe: ["value", "vector", "frame", "interpolation", "remove"]
};
const fields = {
  list: ["kind", "offset", "limit"], get: ["controls", "controls!"],
  set: ["changes", "changes!"], reset: ["changes", "changes!"], keyframe: ["changes", "changes!"]
} as const;

const perChange = (value: { action: string; changes?: Record<string, unknown>[] | undefined }, ctx: z.RefinementCtx) => {
  const allowed = changeFields[value.action];
  if (!allowed || !value.changes) return;
  value.changes.forEach((entry, index) => {
    const at = (key: string, message: string) => ctx.addIssue({ code: "custom", path: ["changes", index, key], message });
    for (const key of ["value", "vector", "frame", "interpolation", "remove"]) {
      if (entry[key] !== undefined && !allowed.includes(key)) at(key, `Not used by ${value.action}.`);
    }
    if (entry.value !== undefined && entry.vector !== undefined) at("vector", "Pass value or vector, not both.");
    if (value.action === "set" && entry.value === undefined && entry.vector === undefined) at("value", "Required by set.");
    if (value.action === "keyframe" && entry.frame === undefined) at("frame", "Required by keyframe.");
    if (entry.remove === true && (entry.value !== undefined || entry.vector !== undefined || entry.interpolation !== undefined)) {
      at("remove", "remove takes no value, vector or interpolation.");
    }
  });
};

export const sceneControlsSchema = z.strictObject({
  action: z.enum(["list", "get", "set", "reset", "keyframe"]),
  ...binding,
  kind: z.enum(["custom_property", "node_group_value", "driver_source"]).optional(),
  offset: z.int().min(0).max(100000).optional(),
  limit: z.int().min(1).max(100).optional(),
  controls: z.array(z.strictObject(ref).superRefine(address)).min(1).max(32).optional(),
  changes: z.array(change).min(1).max(32).optional()
}).superRefine(only(fields, action => !["list", "get"].includes(action))).superRefine(perChange);

const summary = (result: unknown): string => {
  const r = (result ?? {}) as { action?: string; total?: number; controls?: unknown[]; changed?: number;
    effects_total?: { changed?: number } };
  if (r.action === "list") return `${r.total ?? 0} scene controls.`;
  if (r.action === "get") return `${r.controls?.length ?? 0} controls.`;
  return `${r.action ?? "write"}: ${r.changed ?? 0} controls, ${r.effects_total?.changed ?? 0} driven values changed.`;
};

export const sceneControlsTool: ToolDefinition = {
  name: "blender_scene_controls", title: "Scene controls", operation: "scene_controls",
  description: "Find and operate the file's central switches without knowing their names. list ranks custom properties, constant values feeding node-group outputs and inputs read by 2+ drivers (read-only) by how much depends on them; get adds readers and users. set, reset (only to a defined UI or node default) and keyframe (frame; interpolation CONSTANT by default; remove deletes one key) take 1-32 changes, each with control_id (or id_type+id_name+path) and expected_revision from list/get. A batch applies fully or not at all and reads back driven values. Animated controls need keyframe; driven ones are refused. Bools take 0/1. Writes need operation_id + expected_session_id.",
  inputSchema: sceneControlsSchema, outputSchema: commonOutputSchema, annotations: writeAnnotations, readOnly: false,
  text: summary
};
