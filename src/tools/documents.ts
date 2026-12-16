import { z } from "zod";
import { commonOutputSchema } from "../bridge/schemas.js";
import { operationBinding } from "../bridge/modeling-session.js";
import { destructiveAnnotations, readOnlyAnnotations, type ToolDefinition } from "./common.js";

const path = z.string().min(1).max(512);
const sceneName = z.string().min(1).max(63).refine(value => ![...value].some(c => c.charCodeAt(0) < 32 || c.charCodeAt(0) === 127), "No control characters.");
const binding = { operation_id: operationBinding.operation_id.optional(), expected_session_id: operationBinding.expected_session_id.optional() };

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

const fileFields = {
  new: ["discard_unsaved"], open: ["relative_path", "relative_path!", "discard_unsaved"],
  save: ["overwrite_external_changes"], save_as: ["relative_path", "relative_path!", "create_directories", "compress"]
} as const;
const sceneFields = {
  create: ["name", "name!", "mode", "activate"], switch: ["name", "name!"], delete: ["name", "name!", "confirm"]
} as const;
const purgeFields = { preview: ["recursive"], apply: ["recursive", "purge_token", "purge_token!"] } as const;

export const listFilesSchema = z.strictObject({
  subfolder: path.optional(),
  sort: z.enum(["name", "modified"]).default("name"),
  offset: z.int().min(0).max(5000).default(0),
  limit: z.int().min(1).max(200).default(50),
  include_backups: z.boolean().default(false)
});

export const manageFileSchema = z.strictObject({
  action: z.enum(["new", "open", "save", "save_as"]),
  ...binding,
  relative_path: path.optional(),
  discard_unsaved: z.boolean().optional(),
  overwrite_external_changes: z.boolean().optional(),
  create_directories: z.boolean().optional(),
  compress: z.boolean().optional()
}).superRefine(only(fileFields, () => true));

export const manageScenesSchema = z.strictObject({
  action: z.enum(["create", "switch", "delete"]),
  ...binding,
  name: sceneName.optional(),
  mode: z.enum(["empty", "link_copy", "full_copy"]).optional(),
  activate: z.boolean().optional(),
  confirm: z.boolean().optional()
}).superRefine(only(sceneFields, () => true));

export const purgeOrphansSchema = z.strictObject({
  action: z.enum(["preview", "apply"]),
  ...binding,
  recursive: z.boolean().optional(),
  purge_token: z.string().regex(/^[0-9a-f]{64}$/).optional()
}).superRefine(only(purgeFields, action => action === "apply"));

const summary = (result: unknown): string => {
  const r = (result ?? {}) as Record<string, string | boolean | undefined>;
  const file = typeof r.relative_path === "string" ? r.relative_path : r.untitled === true ? "untitled" : undefined;
  const scene = typeof r.active_scene === "string" ? r.active_scene : undefined;
  return [r.action, file && `file ${file}`, scene && `scene ${scene}`,
    r.has_unsaved_changes === true && "unsaved", r.session_changed === true && "new session"]
    .filter(Boolean).join(", ") || "Done.";
};

export const documentTools: ToolDefinition[] = [
  {
    name: "blender_list_files", title: "List Blender files", operation: "list_files",
    description: "List .blend files under the project root (no links, depth 6). Sort by name or modified (newest first); page with offset/next_offset. truncated means more exist. is_active marks the open file.",
    inputSchema: listFilesSchema, outputSchema: commonOutputSchema, annotations: readOnlyAnnotations, readOnly: true,
    text: result => `${(result as { total?: number }).total ?? 0} .blend files.`
  },
  {
    name: "blender_manage_file", title: "Manage Blender file", operation: "manage_file",
    description: "Change the open document. new: empty file. open: project .blend, scripts disabled (reports python_drivers). save: overwrite the open file; refuses FILE_CHANGED_EXTERNALLY unless overwrite_external_changes. save_as: write to a new path that must not exist and make it the open file (save_copy keeps the open file). new/open refuse UNSAVED_CHANGES unless discard_unsaved and start a new session_id. Requires operation_id + expected_session_id; retry with the same pair after a timeout.",
    inputSchema: manageFileSchema, outputSchema: commonOutputSchema, annotations: destructiveAnnotations, readOnly: false,
    timeoutKind: "render", text: summary
  },
  {
    name: "blender_manage_scenes", title: "Manage scenes", operation: "manage_scenes",
    description: "create (mode empty, link_copy or full_copy of the active scene; activate optional), switch, or delete a scene. delete without confirm returns CONFIRMATION_REQUIRED with affected object counts; the last, active or referenced scene is protected. Scene names are in blender_get_status.",
    inputSchema: manageScenesSchema, outputSchema: commonOutputSchema, annotations: destructiveAnnotations, readOnly: false,
    text: summary
  },
  {
    name: "blender_purge_orphans", title: "Purge orphan data", operation: "purge_orphans",
    description: "preview lists unused data-blocks (recursive by default; fake-user data is kept) and returns purge_token. apply removes exactly that set; PURGE_SET_CHANGED if it changed. apply requires operation_id + expected_session_id.",
    inputSchema: purgeOrphansSchema, outputSchema: commonOutputSchema, annotations: destructiveAnnotations, readOnly: false,
    timeoutKind: "render", text: result => `${(result as { action?: string }).action ?? "purge"}: ${(result as { total?: number; removed?: number }).removed ?? (result as { total?: number }).total ?? 0} data-blocks.`
  }
];
