import { z } from "zod";
import { commonOutputSchema } from "../bridge/schemas.js";
import { operationBinding } from "../bridge/modeling-session.js";
import { readOnlyAnnotations, writeAnnotations, type ToolDefinition } from "./common.js";

const path = z.string().min(1).max(512);
const name = z.string().min(1).max(63).refine(value => ![...value].some(c => c.charCodeAt(0) < 32 || c.charCodeAt(0) === 127), "No control characters.");
const objectTypes = ["MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD", "VOLUME", "GREASEPENCIL",
  "ARMATURE", "LATTICE", "EMPTY", "LIGHT", "LIGHT_PROBE", "CAMERA", "SPEAKER"] as const;

export const inspectBlendSchema = z.strictObject({
  relative_path: path,
  kind: z.enum(["collections", "objects", "scenes", "materials"]).optional(),
  offset: z.int().min(0).max(100000).optional(),
  limit: z.int().min(1).max(200).optional(),
  detail: z.strictObject({ kind: z.enum(["collection", "object", "scene", "material"]), name }).optional()
}).superRefine((value, ctx) => {
  if (value.detail !== undefined) {
    for (const key of ["kind", "offset", "limit"] as const) {
      if (value[key] !== undefined) ctx.addIssue({ code: "custom", path: [key], message: "Not used with detail." });
    }
  }
});

export const appendSchema = z.strictObject({
  relative_path: path,
  items: z.array(z.strictObject({ kind: z.enum(["collection", "object", "scene_objects"]), name })).min(1).max(50),
  target_collection: name.optional(),
  offset: z.array(z.number().min(-1e6).max(1e6)).length(3).optional(),
  reuse_materials: z.boolean().optional(),
  exclude_types: z.array(z.enum(objectTypes)).max(objectTypes.length).optional(),
  dry_run: z.boolean().optional(),
  operation_id: operationBinding.operation_id.optional(),
  expected_session_id: operationBinding.expected_session_id.optional()
}).superRefine((value, ctx) => {
  if ((value.operation_id === undefined) !== (value.expected_session_id === undefined) ||
      (value.dry_run !== true && value.operation_id === undefined)) {
    ctx.addIssue({ code: "custom", path: ["operation_id"], message: "Pass operation_id with expected_session_id from blender_get_status." });
  }
  const seen = new Set<string>();
  value.items.forEach((item, index) => {
    const key = `${item.kind}:${item.name}`;
    if (seen.has(key)) ctx.addIssue({ code: "custom", path: ["items", index], message: "Duplicate item." });
    seen.add(key);
  });
  if (value.exclude_types && new Set(value.exclude_types).size !== value.exclude_types.length) {
    ctx.addIssue({ code: "custom", path: ["exclude_types"], message: "Duplicate type." });
  }
});

export const appendTools: ToolDefinition[] = [
  {
    name: "blender_inspect_blend", title: "Inspect Blender file", operation: "inspect_blend",
    description: "Read a project .blend without opening it. Lists collections, objects, scenes or materials (page with offset/next_offset). detail {kind, name} runs an isolated check: dependencies, collection tree, type roles, materials with fingerprints, warnings and a resource estimate against the append budget.",
    inputSchema: inspectBlendSchema, outputSchema: commonOutputSchema, annotations: readOnlyAnnotations, readOnly: true,
    timeoutKind: "render",
    text: result => {
      const r = (result ?? {}) as { total?: number; kind?: string; selected?: unknown[]; fingerprint?: string | null };
      return r.total !== undefined ? `${r.total} ${r.kind ?? "items"}.` : `${r.selected?.length ?? 0} objects in detail.`;
    }
  },
  {
    name: "blender_append", title: "Append from Blender file", operation: "append",
    description: "Append 1-50 items {kind: object|collection|scene_objects, name} from a project .blend into a new collection (target_collection, default \"Append <file>\"), keeping collection trees and flags. Required parents, constraint, driver and modifier targets come along in Dependencies. exclude_types drops unneeded objects of those types; required ones stay (kept_despite_filter). reuse_materials reuses only fingerprint-identical materials. offset moves root objects. An isolated preflight checks budgets first; dry_run returns the plan only. Reports renames. Needs operation_id + expected_session_id unless dry_run.",
    inputSchema: appendSchema, outputSchema: commonOutputSchema, annotations: writeAnnotations, readOnly: false,
    timeoutKind: "render",
    text: result => {
      const r = (result ?? {}) as { dry_run?: boolean; objects?: number | unknown[]; target_collection?: string };
      const count = Array.isArray(r.objects) ? r.objects.length : r.objects ?? 0;
      return `${r.dry_run ? "Plan" : "Appended"}: ${count} objects into ${r.target_collection ?? "collection"}.`;
    }
  }
];
