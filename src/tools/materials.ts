import { assignMaterialSchema, commonOutputSchema, materialSchema } from "../bridge/schemas.js";
import { listMaterials, getMaterial, getMaterialGraph, listMaterialsOutput, getMaterialOutput, getMaterialGraphOutput } from "../bridge/material-inspection-schemas.js";
import { readOnlyAnnotations, writeAnnotations, type ToolDefinition } from "./common.js";
import { manageMaterialSlots } from "../bridge/material-slot-schemas.js";
import { manageImages } from "../bridge/image-schemas.js";
import { manageUV } from "../bridge/uv-schemas.js";
import { analyzeMaterial } from "../bridge/material-analysis-schemas.js";
import { materialLibrary } from "../bridge/material-library-schemas.js";
import { manageMaterials } from "../bridge/material-lifecycle-schemas.js";
import { shaderGraphPatch, shaderGraphPatchOutput } from "../bridge/shader-graph-schemas.js";

import {
  listShaderCapabilities,
  getShaderCapabilities,
  listShaderCapabilitiesOutput,
  getShaderCapabilitiesOutput
} from "../bridge/shader-capability-schemas.js";

export const materialTools: ToolDefinition[] = [
  {
    name: "blender_material_library",
    operation: "material_library",
    title: "Work with reference materials",
    description: "List, read, validate, save or instantiate bridge-material/1 definitions. Export a material with diagnostics for unsupported state. Saves create a new project materials file. from_texture_set defaults to validate_only=true; apply with both replay IDs. Height defaults off.",
    inputSchema: materialLibrary,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "Material library action processed."
  },
  {
    name: "blender_analyze_material",
    operation: "analyze_material",
    title: "Analyze material shading",
    description: "Inspect material, group or world shading with deterministic graph, PBR, image, UV and rendering rules. The all target kind is paginated.",
    inputSchema: analyzeMaterial,
    outputSchema: commonOutputSchema,
    annotations: readOnlyAnnotations,
    readOnly: true,
    text: () => "Material analysis complete."
  },
  {
    name: "blender_manage_uv",
    operation: "manage_uv",
    title: "Manage mesh UVs",
    description: "Inspect or edit base-mesh UV layers, projections, seams and islands. Writes require the current mesh revision and paired operation/session IDs. Face-tag writes also require the tag revision.",
    inputSchema: manageUV,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "UV action processed."
  },
  {
    name: "blender_manage_images",
    operation: "manage_images",
    title: "Manage texture images",
    description: "Scan textures/ for set keys without importing, or manage local texture images. Import a PNG, JPEG, EXR or Radiance HDR under the project textures/ directory, or create a bounded test image.",
    inputSchema: manageImages,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "Image management action processed."
  },
  {
    name: "blender_manage_material_slots",
    operation: "manage_material_slots",
    title: "Manage material slots",
    description: "List revisions or atomically edit object material slots. Mesh reindexing binds the mesh revision. Face assignment also binds an exact face tag and its revision. Confirm shared data edits explicitly.",
    inputSchema: manageMaterialSlots,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "Material slot action processed."
  },
  {
    name: "blender_manage_materials",
    operation: "manage_materials",
    title: "Manage materials",
    description: "Create, duplicate, rename, delete, or change local material settings. Use a g2 revision and paired operation/session IDs for existing writes. Purge defaults to preview and requires exact revision-bound targets to delete.",
    inputSchema: manageMaterials,
    outputSchema: commonOutputSchema,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "Material lifecycle operation processed."
  },
  {
    name: "blender_edit_material_graph",
    operation: "edit_material_graph",
    title: "Edit shader graph",
    description: "Apply an atomic shader graph patch. Read the g2 revision first. Socket addresses are identifiers. A dry run edits a disposable copy. Pair operation_id with expected_session_id for a write.",
    inputSchema: shaderGraphPatch,
    outputSchema: shaderGraphPatchOutput,
    annotations: writeAnnotations,
    readOnly: false,
    text: () => "Shader graph patch processed."
  },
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
  { name: "blender_get_material_graph", operation: "get_material_graph", title: "Inspect material graph", description: "Page material, shader group, or active world nodes, links, or frames.", inputSchema: getMaterialGraph, outputSchema: getMaterialGraphOutput, annotations: readOnlyAnnotations, readOnly: true, text: () => "Inspect material graph." },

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
