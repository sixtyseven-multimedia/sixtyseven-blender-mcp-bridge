import { z } from 'zod';
import { commonOutputSchema, materialNameSchema } from './schemas.js';
const pagination = { offset: z.number().int().min(0).max(100000).default(0), limit: z.number().int().min(1).max(16).default(8) };
export const listMaterials = z.object(pagination).strict();
export const getMaterial = z.object({ material_name: materialNameSchema, ...pagination }).strict();
const graphDomain = z.enum(["nodes", "links", "frames"]);
const treeKind = z.enum(["material", "node_group", "world"]);
export const getMaterialGraph = z.object({
  material_name: materialNameSchema.optional(),
  ...pagination,
  domain: graphDomain.default("nodes"),
  tree_kind: treeKind.optional(),
  group_name: materialNameSchema.describe("Exact Blender shader node group name.").optional(),
  include_props: z.boolean().optional(),
  include_foreign_summary: z.boolean().optional()
}).strict().superRefine((args, ctx) => {
  const kind = args.tree_kind ?? "material";
  for (const [field, needed] of [["material_name", kind === "material"], ["group_name", kind === "node_group"]] as const) {
    if ((args[field] !== undefined) !== needed) {
      ctx.addIssue({ code: "custom", path: [field], message: "Specify only the name matching the tree kind." });
    }
  }
});
const socket = z.object({ name:z.string(), identifier:z.string(), type:z.string(), linked:z.boolean(), default_value:z.union([z.number(),z.boolean(),z.string(),z.array(z.number()),z.null()]), default_readable:z.boolean() });
const node = z.object({ name:z.string(), type:z.string(), active_output:z.boolean(), inputs:z.array(socket), outputs:z.array(socket) });
const link = z.object({from_node:z.string(),from_socket:z.string(),to_node:z.string(),to_socket:z.string(),valid:z.boolean(),muted:z.boolean()});
const summary = z.object({name:z.string(),users:z.number().int(),fake_user:z.boolean(),use_nodes:z.boolean(),node_count:z.number().int(),shader_types:z.array(z.string())});
const page = <T extends z.ZodType>(item:T) => z.object({total:z.number().int(),offset:z.number().int(),next_offset:z.number().int().nullable(),items:z.array(item)});
const revision = z.string().regex(/^[0-9a-f]{64}$/);
export const listMaterialsOutput = commonOutputSchema.extend({result:page(summary).optional()});
export const getMaterialOutput = commonOutputSchema.extend({result:z.object({material:summary,settings:z.object({use_nodes:z.boolean(),diffuse_color:z.array(z.number()).length(4),surface_render_method:z.string().nullable(),blend_method:z.string().nullable()}),revision,principled:page(node)}).optional()});
const graphRevision = z.string().regex(/^g2:[0-9a-f]{64}$/);
const graphNode = node.extend({
  supported: z.boolean().optional(),
  label: z.string().optional(),
  mute: z.boolean().optional(),
  parent: z.string().nullable().optional(),
  location: z.array(z.number()).length(2).optional(),
  props: z.record(z.string(), z.union([z.number(), z.boolean(), z.string()])).optional(),
  group: z.object({ name: z.string(), revision: graphRevision }).optional()
});
export const getMaterialGraphOutput = commonOutputSchema.extend({
  result: page(z.union([graphNode, link])).extend({
    material_name: z.string().optional(),
    revision: revision.optional(),
    domain: graphDomain,
    tree_kind: treeKind.optional(),
    tree_name: z.string().optional(),
    graph_revision: graphRevision.optional(),
    foreign_summary: z.array(z.object({ type: z.string(), count: z.number().int() })).max(16).optional(),
    foreign_type_count: z.number().int().optional()
  }).optional()
});
