import { assignMaterialSchema, commonOutputSchema, materialSchema } from "../bridge/schemas.js";
import { listMaterials, getMaterial, getMaterialGraph, listMaterialsOutput, getMaterialOutput, getMaterialGraphOutput } from "../bridge/material-inspection-schemas.js";
import { readOnlyAnnotations, writeAnnotations, type ToolDefinition } from "./common.js";

import {
  listShaderCapabilities,
  getShaderCapabilities,
  listShaderCapabilitiesOutput,
  getShaderCapabilitiesOutput
} from "../bridge/shader-capability-schemas.js";

export const materialTools: ToolDefinition[] = [
  {
    name: "blender_list_shader_capabilities",
    operation: "list_shader_capabilities",
    title: "List shader capabilities",
    description: "List registered shader node types and declared bridge support. Registration does not establish material context suitability or write eligibility.",
    inputSchema: listShaderCapabilities,
    outputSchema: listShaderCapabilitiesOutput,
    annotations: readOnlyAnnotations,
    readOnly: true,
    text: () => "List shader capabilities."
  },
  {
    name: "blender_get_shader_capabilities",
    operation: "get_shader_capabilities",
    title: "Inspect shader capabilities",
    description: "Inspect an exact top-level material node and its paged sockets. Values are socket defaults, not evaluated shader results. RNA bounds are not semantic limits. Discovery does not modify Blender data or authorize writes.",
    inputSchema: getShaderCapabilities,
    outputSchema: getShaderCapabilitiesOutput,
    annotations: readOnlyAnnotations,
    readOnly: true,
    text: () => "Inspect shader capabilities."
  },
  { name: "blender_list_materials", operation: "list_materials", title: "List materials", description: "Page exact material datablocks sorted by name.", inputSchema: listMaterials, outputSchema: listMaterialsOutput, annotations: readOnlyAnnotations, readOnly: true, text: () => "List materials." },
  { name: "blender_get_material", operation: "get_material", title: "Inspect material", description: "Read viewport settings and paged Principled nodes by type. Linked defaults are not effective shader values. Revision covers inspected top-level fields only.", inputSchema: getMaterial, outputSchema: getMaterialOutput, annotations: readOnlyAnnotations, readOnly: true, text: () => "Inspect material." },
  { name: "blender_get_material_graph", operation: "get_material_graph", title: "Inspect material graph", description: "Page top-level nodes or links; no recursive group inspection. Revision covers inspected fields only.", inputSchema: getMaterialGraph, outputSchema: getMaterialGraphOutput, annotations: readOnlyAnnotations, readOnly: true, text: () => "Inspect material graph." },

  {
    name: "blender_create_or_update_material",
    title: "Create Or Update Blender Material",
    description: "Create or update a Principled BSDF material using only fixed, bounded material fields.",
    operation: "create_or_update_material",
    inputSchema: materialSchema,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "Material created or updated."
  },
  {
    name: "blender_assign_material",
    title: "Assign Blender Material",
    description: "Assign an existing material to a mesh-compatible object without deleting unrelated material datablocks.",
    operation: "assign_material",
    inputSchema: assignMaterialSchema,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "Material assigned."
  }
];
