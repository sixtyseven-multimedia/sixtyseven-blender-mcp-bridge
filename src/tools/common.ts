import type { z } from "zod";
import { BridgeError } from "../errors.js";
import type { BlenderBridgeClient } from "../bridge/client.js";
import type { BridgeOperation } from "../bridge/protocol.js";
import { renderPreview } from "./render-core.js";

export interface ToolAnnotations {
  readOnlyHint: boolean;
  destructiveHint: boolean;
  openWorldHint: boolean;
  idempotentHint?: boolean;
}

export interface ToolDefinition {
  name: `blender_${string}`;
  title: string;
  description: string;
  operation: BridgeOperation;
  inputSchema: z.ZodType<unknown>;
  outputSchema: z.ZodType<unknown>;
  annotations: ToolAnnotations;
  readOnly: boolean;
  timeoutKind?: "normal" | "render";
  text: (result: unknown) => string;
  meta?: Record<string, unknown>;
}

export interface ToolHandlerOptions {
  commandTimeoutMs: number;
  renderTimeoutMs: number;
}

export interface ToolRequestContext {
  signal?: AbortSignal;
}

export type ToolResult = {
  content: (
    | { type: "text"; text: string }
    | { type: "image"; data: string; mimeType: string }
  )[];
  structuredContent?: Record<string, unknown>;
  isError?: boolean;
  _meta?: Record<string, unknown>;
};

export type ToolHandler = (args: unknown, context?: ToolRequestContext) => Promise<ToolResult>;

export const readOnlyAnnotations: ToolAnnotations = {
  readOnlyHint: true,
  destructiveHint: false,
  openWorldHint: false,
  idempotentHint: true
};

export const writeAnnotations: ToolAnnotations = {
  readOnlyHint: false,
  destructiveHint: false,
  openWorldHint: false
};

export const destructiveAnnotations: ToolAnnotations = {
  readOnlyHint: false,
  destructiveHint: true,
  openWorldHint: false
};

export const textFromObject = (prefix: string, result: unknown): string => {
  if (typeof result === "object" && result !== null && "name" in result && typeof result.name === "string") {
    return `${prefix}: ${result.name}`;
  }
  return prefix;
};

const stripPreviewImage = (value: unknown): unknown => {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return value;
  }
  const record = value as Record<string, unknown>;
  const output: Record<string, unknown> = {};
  for (const [key, item] of Object.entries(record)) {
    if (key !== "image_base64") {
      output[key] = item;
    }
  }
  return output;
};

const editDistance = (source: string, target: string): number => {
  let previous = Array.from({ length: target.length + 1 }, (_, index) => index);
  for (let row = 1; row <= source.length; row += 1) {
    const current = [row];
    for (let column = 1; column <= target.length; column += 1) {
      current[column] = Math.min(
        current[column - 1]! + 1,
        previous[column]! + 1,
        previous[column - 1]! + Number(source[row - 1] !== target[column - 1])
      );
    }
    previous = current;
  }
  return previous[target.length]!;
};

const issueHints = (issue: z.core.$ZodIssue) => {
  const values = issue.code === "invalid_value" ? issue.values :
    issue.code === "invalid_union" && "options" in issue ? issue.options : undefined;
  if (values?.length && values.every(value => typeof value === "string")) {
    let input = issue.input;
    if (issue.code === "invalid_union" && issue.discriminator && typeof input === "object" && input !== null) {
      input = (input as Record<string, unknown>)[issue.discriminator];
    }
    const allowed = values;
    if (typeof input !== "string") return { allowed };
    const limit = Math.max(2, Math.floor(input.length / 3));
    let closest: string | undefined;
    let best = limit + 1;
    for (const candidate of allowed) {
      if (Math.abs(input.length - candidate.length) > limit) continue;
      const distance = editDistance(input, candidate);
      if (distance < best) {
        closest = candidate;
        best = distance;
      }
    }
    return closest === undefined ? { allowed } : { allowed, closest };
  }
  if (issue.code === "too_small" && typeof issue.minimum === "number") {
    return { bounds: issue.exact ? { min: issue.minimum, max: issue.minimum } : { min: issue.minimum } };
  }
  if (issue.code === "too_big" && typeof issue.maximum === "number") {
    return { bounds: issue.exact ? { min: issue.maximum, max: issue.maximum } : { max: issue.maximum } };
  }
  return {};
};

export const makeToolHandler =
  (definition: ToolDefinition, client: BlenderBridgeClient, options: ToolHandlerOptions) =>
  async (rawArgs: unknown, extra?: ToolRequestContext): Promise<ToolResult> => {
    const parsed = definition.inputSchema.safeParse(rawArgs ?? {}, { reportInput: true });
    if (!parsed.success) {
      return {
        structuredContent: {
          ok: false,
          error: {
            code: "VALIDATION_ERROR",
            message: "Tool input did not match the required schema.",
            details: { issues: parsed.error.issues.map((issue) => ({ path: issue.path, message: issue.message, ...issueHints(issue) })) }
          }
        },
        content: [{ type: "text", text: "Validation failed for Blender tool input." }],
        isError: true
      };
    }

    try {
      const render = definition.operation === "render_preview"
        ? await renderPreview(client, parsed.data, options.renderTimeoutMs, extra?.signal) : undefined;
      if (render && !render.ok) throw render.error;
      const bridge = render?.ok ? render.bridge : await client.call(definition.operation, parsed.data, {
        readOnly: definition.readOnly,
        timeoutMs: definition.timeoutKind === "render" ? options.renderTimeoutMs : options.commandTimeoutMs,
        ...(extra?.signal ? { signal: extra.signal } : {})
      });
      const renderRecord =
        (definition.operation === "render_preview" || definition.operation === "get_export") && typeof bridge.result === "object" && bridge.result !== null
          ? (bridge.result as Record<string, unknown>)
          : undefined;
      const imageBase64 = renderRecord?.image_base64;
      const mimeType = renderRecord?.mime_type;
      // Temporary PoC: duplicate only small previews into structuredContent.
      const exposePreview = typeof imageBase64 === "string" &&
        imageBase64.length <= 65536 && typeof mimeType === "string";
      const result = (definition.operation === "render_preview" || definition.operation === "get_export") && !exposePreview
        ? stripPreviewImage(bridge.result)
        : bridge.result;
      const content: ToolResult["content"] = [{ type: "text", text: definition.text(result) }];
      if (typeof imageBase64 === "string" && typeof mimeType === "string") {
        content.push({ type: "image", data: imageBase64, mimeType });
      }
      return {
        structuredContent: {
          ok: true,
          result,
          warnings: bridge.warnings,
          request_id: bridge.requestId
        },
        content
      };
    } catch (error) {
      const bridgeError =
        error instanceof BridgeError
          ? error
          : new BridgeError({ code: "INTERNAL_ERROR", message: "Unexpected MCP tool failure." });
      return {
        structuredContent: {
          ok: false,
          error: {
            code: bridgeError.code,
            message: bridgeError.message,
            details: bridgeError.details ?? {}
          },
          request_id: bridgeError.requestId
        },
        content: [{ type: "text", text: `${bridgeError.code}: ${bridgeError.message}` }],
        isError: true
      };
    }
  };
