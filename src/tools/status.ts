import { z } from "zod";
import { H8_FIELDS } from "../bridge/h8-fields.js";
import { commonOutputSchema, getSceneSummarySchema, noInputSchema } from "../bridge/schemas.js";
import { readOnlyAnnotations, type ToolDefinition } from "./common.js";

const operationStatusInput = z.strictObject({
  operation_id: z.string().regex(/^[A-Za-z0-9_-]+$/).min(1).max(H8_FIELDS.MAX_OPERATION_ID).optional(),
  request_id: z.string().regex(/^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$/).optional()
}).refine(({ operation_id, request_id }) => (operation_id === undefined) !== (request_id === undefined),
  "Supply exactly one operation_id or request_id.");

export const statusTools: ToolDefinition[] = [
  {
    name: "blender_get_operation_status",
    title: "Get Blender Operation Status",
    description: "Read a request or operation state from the current Blender bridge session.",
    operation: "get_operation_status",
    inputSchema: operationStatusInput,
    outputSchema: commonOutputSchema,
    annotations: readOnlyAnnotations,
    readOnly: true,
    text: () => "Blender operation status retrieved."
  },
  {
    name: "blender_get_status",
    title: "Get Blender Bridge Status",
    description: "Inspect the local Blender bridge, active scene, render engine, object count, and project-root status.",
    operation: "get_status",
    inputSchema: noInputSchema,
    outputSchema: commonOutputSchema,
    annotations: readOnlyAnnotations,
    readOnly: true,
    text: () => "Blender status retrieved."
  },
  {
    name: "blender_get_scene_summary",
    title: "Get Blender Scene Summary",
    description: "Return a bounded summary of the active Blender scene without mesh geometry, animation curves, or custom properties.",
    operation: "get_scene_summary",
    inputSchema: getSceneSummarySchema,
    outputSchema: commonOutputSchema,
    annotations: readOnlyAnnotations,
    readOnly: true,
    text: () => "Blender scene summary retrieved."
  }
];
