import type { ToolRegistrar } from "../sdk/adapter.js";
import type { BlenderBridgeClient } from "../bridge/client.js";
import type { AppConfig } from "../config.js";
import { exportTools } from "./export.js";
import { documentTools } from "./documents.js";
import { sceneControlsTool } from "./scene-controls.js";
import { appendTools } from "./append.js";
import { animationTools } from "./animation.js";
import { transformTool } from "./apply-transform.js";
import { bevelTool } from "./mesh-bevel.js";
import { manageTool } from "./manage-modifiers.js";
import { cleanupTool } from "./cleanup.js";
import { constructTool } from "./construct.js";
import { deformTool } from "./deform.js";
import { sweepTool } from "./sweep.js";
import { organizeTool } from "./organize.js";
import { solidTool } from "./solid.js";
import { measureTool } from "./measure.js";
import { selectElements, tagElements } from "./selection.js";
import { cameraTools } from "./camera.js";
import { fileTools } from "./files.js";
import { lightTools } from "./lights.js";
import { materialTools } from "./materials.js";
import { formTools } from "./forms.js";
import { curveTools } from "./curves.js";
import { typographyTools } from "./typography.js";
import { meshTools } from "./mesh.js";
import { objectTools } from "./objects.js";
import { renderTools } from "./render.js";
import { sceneTools } from "./scene.js";
import { makeToolHandler, type ToolDefinition } from "./common.js";
import { skillTools } from "./skills.js";
import { emptyRegistry, type SkillRegistry } from "../skill-package/loader.js";
import type { Logger } from "../logger.js";
import { statusTools } from "./status.js";
import { inputForRegistration } from "./input-publication.js";
import { makePreviewUiHandler, previewUiTool } from "./preview-ui.js";

export const TOOL_DEFINITIONS: ToolDefinition[] = [
  ...statusTools,
  ...objectTools,
  ...meshTools,
  ...curveTools,
  ...typographyTools,
  ...formTools,
  ...materialTools,
  ...lightTools,
  ...cameraTools,
  ...sceneTools,
  ...renderTools,
  ...fileTools,
  measureTool,
  selectElements,
  tagElements,
  solidTool,
  organizeTool,
  sweepTool,
  deformTool,
  constructTool,
  cleanupTool,
  manageTool,
  bevelTool,
  transformTool,
  ...animationTools, ...exportTools, ...documentTools, sceneControlsTool, ...appendTools
];

export const effectiveTools = (config: AppConfig) => [
  ...TOOL_DEFINITIONS, ...(config.previewUi ? [previewUiTool] : []), ...skillTools
];

/**
 * Tools whose result carries an image for the model. They publish no output schema:
 * ChatGPT's code mode returns only structuredContent for tools that declare one and
 * drops the image content items (blind A/B test, 16 December 2026). blender_get_export
 * returns a JPEG of a finished frame with preview_frame and lost it the same way in the
 * R03 host acceptance (19 December 2026). The handlers still return the same structuredContent.
 */
export const MODEL_IMAGE_TOOLS: ReadonlySet<string> = new Set(["blender_render_preview", "blender_show_preview", "blender_get_export"]);

export const registerTools = (server: ToolRegistrar, client: BlenderBridgeClient, config: AppConfig,
  registry: SkillRegistry = emptyRegistry(), logger?: Logger): void => {
  for (const definition of effectiveTools(config)) {
    const options = { commandTimeoutMs: config.commandTimeoutMs, renderTimeoutMs: config.renderTimeoutMs };
    const handler = "bind" in definition ? definition.bind(registry, logger) :
      definition.name === previewUiTool.name ? makePreviewUiHandler(client, options) : makeToolHandler(definition, client, options);
    server.registerTool(
      definition.name,
      {
        title: definition.title,
        description: definition.description,
        inputSchema: inputForRegistration(definition.inputSchema, definition.name),
        ...(MODEL_IMAGE_TOOLS.has(definition.name) ? {} : { outputSchema: definition.outputSchema }),
        structuredInputDiagnostics: definition.name === "blender_edit_animation" || definition.name === "blender_measure" || definition.name === "blender_analyze_geometry" ||
          definition.name === "blender_select_elements" || definition.name === "blender_tag_elements" || definition.name === "blender_create_solid" || definition.name === "blender_organize_objects" || definition.name === "blender_create_sweep" || definition.name === "blender_mesh_deform" || definition.name === "blender_apply_transform" || definition.name === "blender_mesh_construct" || definition.name === "blender_mesh_cleanup" || definition.name === "blender_manage_modifiers" || definition.name === "blender_mesh_bevel",
        annotations: definition.annotations,
        ...(definition.meta ? { _meta: definition.meta } : {})
      },
      handler
    );
  }
};
