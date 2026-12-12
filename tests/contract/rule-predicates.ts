// One predicate per runtime-only rule, written by hand and independent of Zod and of any schema.
// They exist to PROVE rule isolation: a vector filed under such a rule must violate that rule and no other
// runtime-only rule, even where the runtime reports several rules through one message-less refine.
// They are a second statement of the rules, not the validator: the runtime stays the only authority.
import { isDeepStrictEqual } from "node:util";
import type { Args, Inventory, Json } from "./data.js";

export interface RulePredicate {
  /** Tools the rule applies to; "*" for every tool. */
  tools: readonly string[] | "*";
  violated: (args: Args, tool: string, inventory: Inventory) => boolean;
}

const isObject = (v: Json | undefined): v is { [key: string]: Json } => typeof v === "object" && v !== null && !Array.isArray(v);
const list = (v: Json | undefined): Json[] => (Array.isArray(v) ? v : []);
const text = (v: Json | undefined): string | undefined => (typeof v === "string" ? v : undefined);
const hasDuplicates = (values: Json[]): boolean => new Set(values.map((v) => JSON.stringify(v))).size !== values.length;
// Mirrors the runtime comparison `a.some((x, j) => x !== b[j])`: componentwise ===, so +0 and -0 are the same coordinate.
const sameCoordinate = (a: Json | undefined, b: Json | undefined): boolean =>
  Array.isArray(a) && Array.isArray(b) ? a.length === b.length && a.every((x, j) => x === b[j]) : isDeepStrictEqual(a, b);
const consecutiveEqual = (values: Json[]): boolean => values.some((v, i) => i > 0 && sameCoordinate(v, values[i - 1]));
const zeroVector = (v: Json | undefined): boolean => list(v).length > 0 && list(v).every((c) => c === 0);
const absent = (args: Args, ...keys: string[]): boolean => keys.every((k) => args[k] === undefined);

const NAME_FIELDS = [
  "name", "new_name", "collection_name", "source_name", "current_name", "object_name", "modifier_name", "mirror_object_name",
  "camera_name", "material_name", "node_name", "operand_name"
];
const SIZE_FIELDS = ["vertices", "segments", "ring_count", "radius", "depth", "major_radius", "minor_radius"];
const NEW_GEOMETRY_NAME: Record<string, string> = {
  create_mesh: "name", create_curve: "name", loft_profiles: "name", sweep_custom_profile: "name",
  set_shading: "new_name", edit_curve: "new_name", sweep_profile: "new_name", convert_to_mesh: "new_name", boolean: "new_name", edit_mesh: "new_name"
};
const RENAMING_TOOLS = ["set_shading", "edit_mesh", "edit_curve", "sweep_profile", "convert_to_mesh"];
const CURVES = ["create_curve", "edit_curve"];

const path = (args: Args): string | undefined => text(args.relative_path);
const meshElements = (args: Args): Json[][] => [...list(args.edges), ...list(args.faces)].map(list);
const points = (args: Args): { [key: string]: Json }[] => list(args.points).filter(isObject);
const selection = (args: Args): { [key: string]: Json } => (isObject(args.selection) ? args.selection : {});

/** Fields of the chosen union variant, and of all variants, taken from the hand-written inventory. */
const variantFields = (args: Args, tool: string, inventory: Inventory) => {
  const shape = inventory.tools[tool]!;
  const chosen = shape.variants[text(args[shape.tag ?? ""]) ?? ""];
  const all = new Set(Object.values(shape.variants).flatMap((f) => Object.keys(f)));
  return { shape, chosen, all };
};

const foreignField = (args: Args, tool: string, inventory: Inventory): boolean => {
  const { chosen, all } = variantFields(args, tool, inventory);
  return chosen !== undefined && Object.keys(args).some((k) => all.has(k) && !(k in chosen));
};

export const PREDICATES: Record<string, RulePredicate> = {
  "R-H9-MATERIAL-REPLAY": { tools: ["manage_materials"], violated: a => a.action === "rename" && a.expected_session_id === undefined },
  "R-H9-SLOTS-TAG": { tools: ["manage_material_slots"], violated: a => a.action === "assign_faces" && a.expected_tag_revision === undefined },
  "R-H9-UV-TAG": { tools: ["manage_uv"], violated: a => a.face_tag !== undefined && a.expected_tag_revision === undefined },
  "R-H9-ANALYSIS-TARGET": { tools: ["analyze_material"], violated: a => (a.target_kind === undefined || a.target_kind === "material") && a.target_name === undefined },
  "R-H9-LIBRARY-SOURCE": { tools: ["material_library"], violated: a => a.action === "validate" && absent(a, "definition", "definition_name") },
  "R-H10-SVG-SOURCE": { tools: ["import_svg"], violated: a => (a.path === undefined) === (a.svg_content === undefined) },
  "R-H9-RENDER-REPLAY": { tools: ["configure_render"], violated: a => a.action === "set" && a.operation_id === undefined },
  "R-H9-PREVIEW-MATERIAL": { tools: ["render_preview"], violated: a => a.view_mode === "material" && a.material_names === undefined },
  "R-NAME-NULL-BYTE": { tools: "*", violated: (a) => NAME_FIELDS.some((f) => text(a[f])?.includes("\0") === true) },
  "R-PRIMITIVE-PER-TYPE": {
    tools: ["create_primitive"],
    violated: (a, tool, inventory) => {
      const { chosen } = variantFields(a, tool, inventory);
      return chosen !== undefined && SIZE_FIELDS.some((f) => a[f] !== undefined && !(f in chosen));
    }
  },
  "R-TRANSFORM-AT-LEAST-ONE": { tools: ["set_transform"], violated: (a) => absent(a, "location", "rotation_euler", "scale") },
  "R-TRANSFORM-ZERO-SCALE": { tools: ["set_transform"], violated: (a) => list(a.scale).includes(0) && a.allow_zero_scale !== true },
  "R-VISIBILITY-AT-LEAST-ONE": { tools: ["set_visibility"], violated: (a) => absent(a, "hide_viewport", "hide_render") },
  "R-CAMERA-CLIP-ORDER": {
    tools: ["create_or_update_camera"],
    violated: (a) => typeof a.clip_start === "number" && typeof a.clip_end === "number" && a.clip_start >= a.clip_end
  },
  "R-WORLD-AT-LEAST-ONE": { tools: ["set_world"], violated: (a) => absent(a, "color", "strength") },
  "R-DELETE-UNIQUE": { tools: ["delete_objects"], violated: (a) => hasDuplicates(list(a.names)) },
  "R-DELETE-NULL-BYTE": { tools: ["delete_objects"], violated: (a) => list(a.names).some((n) => text(n)?.includes("\0") === true) },
  "R-PATH-RELATIVE": { tools: ["save_copy"], violated: (a) => /^([\\/]|[A-Za-z]:)/.test(path(a) ?? "") },
  "R-PATH-NO-TRAVERSAL": { tools: ["save_copy"], violated: (a) => (path(a) ?? "").split(/[\\/]/).includes("..") },
  "R-PATH-SUFFIX": { tools: ["save_copy"], violated: (a) => path(a) !== undefined && !path(a)!.toLowerCase().endsWith(".blend") },
  "R-PATH-NULL-BYTE": { tools: ["save_copy"], violated: (a) => path(a)?.includes("\0") === true },
  "R-NEW-NAME-BYTES": {
    tools: Object.keys(NEW_GEOMETRY_NAME),
    violated: (a, tool) => Buffer.byteLength(text(a[NEW_GEOMETRY_NAME[tool]!]) ?? "", "utf8") > 63
  },
  "R-MESH-INDEX-RANGE": {
    tools: ["create_mesh"],
    violated: (a) => Array.isArray(a.vertices) && meshElements(a).some((e) => e.some((i) => typeof i === "number" && i >= (a.vertices as Json[]).length))
  },
  "R-MESH-UNIQUE-INDICES": { tools: ["create_mesh"], violated: (a) => meshElements(a).some(hasDuplicates) },
  "R-MESH-UNIQUE-ELEMENTS": {
    tools: ["create_mesh"],
    violated: (a) =>
      [a.edges, a.faces].some((group) => hasDuplicates(list(group).map((e) => [...list(e)].sort((x, y) => Number(x) - Number(y)))))
  },
  "R-MESH-CORNERS": { tools: ["create_mesh"], violated: (a) => list(a.faces).reduce<number>((n, f) => n + list(f).length, 0) > 1048576 },
  "R-NEW-NAME-DIFFERS": { tools: RENAMING_TOOLS, violated: (a) => a.name !== undefined && a.name === a.new_name },
  "R-EDIT-NONZERO-DELTA": { tools: ["edit_mesh"], violated: (a) => zeroVector(a.delta) },
  "R-EDIT-NONZERO-NORMAL": { tools: ["edit_mesh"], violated: (a) => zeroVector(a.plane_normal) },
  "R-EDIT-UNIQUE-SELECTION": { tools: ["edit_mesh"], violated: (a) => hasDuplicates(list(selection(a).indices)) },
  "R-SELECTION-ALL-NO-INDICES": { tools: ["edit_mesh"], violated: (a) => selection(a).mode === "all" && selection(a).indices !== undefined },
  "R-SELECTION-INDICES-REQUIRED": { tools: ["edit_mesh"], violated: (a) => selection(a).mode === "indices" && selection(a).indices === undefined },
  "R-ADD-MODIFIER-BOOLEAN-OPERAND": { tools: ["add_modifier"], violated: a => a.modifier_type === "boolean" && a.operand_name === undefined },
  "R-UNION-VARIANT-REQUIRED": {
    tools: ["edit_mesh"],
    violated: (a, tool, inventory) => {
      const { shape, chosen } = variantFields(a, tool, inventory);
      const common = (field: string) => Object.values(shape.variants).every((f) => f[field] === "required");
      return chosen !== undefined && Object.entries(chosen).some(([f, spec]) => spec === "required" && !common(f) && a[f] === undefined);
    }
  },
  "R-UNION-FOREIGN-FIELD-add_modifier": { tools: ["add_modifier"], violated: foreignField },
  "R-UNION-FOREIGN-FIELD-edit_mesh": { tools: ["edit_mesh"], violated: foreignField },
  "R-CURVE-CYCLIC-MIN3": { tools: CURVES, violated: (a) => a.cyclic === true && Array.isArray(a.points) && a.points.length < 3 },
  "R-CURVE-WEIGHT-NURBS-ONLY": { tools: CURVES, violated: (a) => a.kind !== "nurbs" && points(a).some((p) => p.weight !== undefined) },
  "R-CURVE-NO-COINCIDENT": {
    tools: CURVES,
    violated: (a) => {
      const co = points(a).map((p) => p.co ?? null);
      return consecutiveEqual(co) || (a.cyclic === true && co.length > 1 && sameCoordinate(co[0], co[co.length - 1]));
    }
  },
  "R-LOFT-EQUAL-ROWS": { tools: ["loft_profiles"], violated: (a) => a.resample === undefined && new Set(list(a.profiles).map((r) => list(r).length)).size > 1 },
  "R-LOFT-CLOSED-MIN3": { tools: ["loft_profiles"], violated: (a) => a.closed === true && list(a.profiles).length > 0 && list(list(a.profiles)[0]).length < 3 },
  "R-SWEEP-CLOSED-MIN3": { tools: ["sweep_custom_profile"], violated: (a) => a.closed_profile !== false && Array.isArray(a.profile) && a.profile.length < 3 },
  "R-SWEEP-CAPS-NEED-CLOSED": { tools: ["sweep_custom_profile"], violated: (a) => a.caps === true && a.closed_profile === false },
  "R-SWEEP-UNIQUE-PROFILE": { tools: ["sweep_custom_profile"], violated: (a) => hasDuplicates(list(a.profile)) },
  "R-SWEEP-NO-REPEATED-PATH": { tools: ["sweep_custom_profile"], violated: (a) => consecutiveEqual(list(a.path)) },
  "R-T1-TARGET": {
    tools: ["edit_material_graph"],
    violated: (a) => a.target_kind === "world" ? a.create_if_missing === true : a.target_name === undefined
  },
  "R-T1-REVISION": {
    tools: ["edit_material_graph"],
    violated: (a) => a.create_if_missing !== true && a.expected_revision === undefined
  },
  "R-T1-SESSION": {
    tools: ["edit_material_graph"],
    violated: (a) => (a.operation_id === undefined) !== (a.expected_session_id === undefined) ||
      (a.validate_only !== true && a.operation_id === undefined)
  },
  "R-T1-REMOVE-FIELDS": {
    tools: ["edit_material_graph"],
    violated: (a) => list(a.ops).some(item => isObject(item) && item.op === "remove_node" &&
      Object.keys(item).some(key => key !== "op" && key !== "node"))
  },
  "R-MATERIAL-GRAPH-TARGET": {
    tools: ["get_material_graph"],
    violated: (args) => {
      const kind = args.tree_kind ?? "material";
      return (args.material_name !== undefined) !== (kind === "material") ||
        (args.group_name !== undefined) !== (kind === "node_group");
    }
  },
  "R-MEASURE-UNIQUE-IDS": {
    tools: ["measure"],
    violated: (a) => hasDuplicates(list(a.queries).flatMap(query =>
      query && typeof query === "object" && !Array.isArray(query) && typeof query.id === "string" ? [query.id] : []))
  },
  "R-BOOLEAN-DISTINCT": {
    tools: ["boolean"],
    violated: (a) => {
      const names = [a.name, a.operand_name, a.new_name];
      return names.every((n) => typeof n === "string") && new Set(names).size < 3;
    }
  }
};

/** Runtime-only rules violated by these arguments, sorted. */
export const violatedRules = (args: Args, tool: string, inventory: Inventory): string[] =>
  Object.entries(PREDICATES)
    .filter(([, p]) => (p.tools === "*" || p.tools.includes(tool)) && p.violated(args, tool, inventory))
    .map(([id]) => id)
    .sort();
