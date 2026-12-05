import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { z } from "zod";
import { addModifierSchema, nameSchema, vector3Schema } from "../../src/bridge/schemas.js";
import { inputForRegistration, projectRegisteredInput } from "../../src/tools/input-publication.js";
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";

const name = nameSchema.describe("Exact name of the synthetic test object.");
const distance = z.number().min(-1000).max(1000);
const subdivisions = z.number().int().min(1).max(32);
const step = <T extends string, S extends z.ZodRawShape>(kind: T, fields: S) =>
  z.strictObject({ kind: z.literal(kind), ...fields });

const constructionStep = z.discriminatedUnion("kind", [
  step("translate", { translation: vector3Schema }),
  step("rotate", { angle_deg: z.number().min(-360).max(360), axis: z.enum(["x", "y", "z"]) }),
  step("scale", { factor: z.number().min(0.001).max(100) }),
  step("bevel", { width: z.number().min(0.001).max(100), segments: subdivisions.default(1) }),
  step("extrude", { distance }),
  step("inset", { thickness: z.number().min(0.001).max(100) }),
  step("loop_cut", { cuts: subdivisions }),
  step("subdivide", { cuts: subdivisions }),
  step("offset_loops", { distance }),
  step("bisect", { plane_origin: vector3Schema, plane_normal: vector3Schema }),
  step("spin", { spin_steps: subdivisions, angle_deg: z.number().min(-360).max(360) }),
  step("bridge", { loop_a: z.number().int().nonnegative(), loop_b: z.number().int().nonnegative() }),
  step("fill", {}),
  step("grid_fill", { span: subdivisions }),
  step("fill_holes", { max_sides: subdivisions }),
  step("duplicate", {}),
  step("mirror", { axis: z.enum(["x", "y", "z"]) })
]);
const construction = z.strictObject({ name, steps: z.array(constructionStep).min(1).max(16) });
const modifierDefinition = z.discriminatedUnion("modifier_type", addModifierSchema.options.map(
  (option) => option.omit({ object_name: true, modifier_name: true })
));
const modifierManagement = z.strictObject({
  name,
  actions: z.array(z.discriminatedUnion("kind", [
    step("remove", { modifier_name: name }),
    step("enable", { modifier_name: name, enabled: z.boolean() }),
    step("replace", { modifier_name: name, definition: modifierDefinition })
  ])).min(1).max(16)
});
const synthetic = (toolName: string, description: string, schema: z.ZodType) => ({
  name: toolName, description, schema, published: projectRegisteredInput(schema, toolName)
});

const constructTool = synthetic("blender_mesh_construct", "Perform ordered mesh construction steps in one call.", construction);
const manageTool = synthetic("blender_manage_modifiers", "Change existing modifiers in order, including replacing their definitions.", modifierManagement);
const representativeNames = [
  "get_operation_status", "restore_checkpoint", "select_elements", "tag_elements", "measure",
  "get_modifiers", "apply_transform", "mesh_bevel", "mesh_deform", "mesh_cleanup", "write_splines",
  "query_curve", "create_sweep", "create_loft", "create_solid", "organize_objects", "arrange_objects",
  "add_deform_modifier", "add_normal_modifier", "representative_inspect_edges", "representative_inspect_faces",
  "representative_inspect_shells"
];
const proxyInput = z.strictObject({ name, limit: z.number().int().min(1).max(512).optional() });

const size = process.argv[2] ?? "39";
if (size !== "39" && size !== "62") throw new Error("V1 catalog size must be 39 or 62.");
const definitions = [
  ...TOOL_DEFINITIONS.map((tool) => ({
    name: tool.name, description: tool.description, schema: tool.inputSchema,
    published: inputForRegistration(tool.inputSchema, tool.name)
  })),
  constructTool,
  ...(size === "62" ? [
    manageTool,
    ...representativeNames.map((toolName) => synthetic(
      "blender_" + toolName, "Synthetic catalog entry for " + toolName.replaceAll("_", " ") + ".", proxyInput
    ))
  ] : [])
];
const tools = definitions.map((tool) => {
  const { $schema: _dialect, ...inputSchema } = z.toJSONSchema(tool.published, { io: "input", target: "draft-7" });
  return { name: tool.name, description: "[V1 fixture only] " + tool.description, inputSchema: { ...inputSchema, type: "object" as const } };
});
if (tools.length !== Number(size)) throw new Error("Unexpected V1 catalog size.");

const server = new Server({ name: "blender-h8-v1-recorder", version: "0.1.0" }, { capabilities: { tools: {} } });
server.setRequestHandler(ListToolsRequestSchema, () => {
  const result = { tools };
  process.stderr.write(JSON.stringify({ event: "catalog", count: tools.length, utf8_bytes: Buffer.byteLength(JSON.stringify(result)) }) + "\n");
  return result;
});
server.setRequestHandler(CallToolRequestSchema, ({ params }) => {
  const definition = definitions.find((tool) => tool.name === params.name);
  const parsed = definition?.schema.safeParse(params.arguments ?? {});
  const record = {
    event: "fixture_call", tool: definition?.name ?? "unknown", accepted: parsed?.success ?? false,
    ...(parsed?.success ? {} : { issues: parsed?.error.issues.map(({ code, path }) => ({ code, path })) ?? [] })
  };
  process.stderr.write(JSON.stringify(record) + "\n");
  return { isError: !record.accepted, content: [{ type: "text", text: JSON.stringify(record) }] };
});
await server.connect(new StdioServerTransport());
