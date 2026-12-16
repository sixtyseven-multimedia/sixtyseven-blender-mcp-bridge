import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import type { Readable, Writable } from "node:stream";
import { z } from "zod";
import { normalizeObjectSchema } from "@modelcontextprotocol/sdk/server/zod-compat.js";
import { toJsonSchemaCompat } from "@modelcontextprotocol/sdk/server/zod-json-schema-compat.js";
import type { ToolAnnotations, ToolHandler } from "../tools/common.js";
import { commonOutputSchema } from "../bridge/schemas.js";
import { publishH8Input } from "./h8-input-projection.js";

export interface ToolRegistrar {
  registerTool(name: string, config: {
    title: string;
    description: string;
    inputSchema: z.ZodType<unknown>;
    structuredInputDiagnostics?: boolean;
    outputSchema?: z.ZodType<unknown>;
    annotations: ToolAnnotations;
    _meta?: Record<string, unknown>;
  }, handler: ToolHandler): unknown;
}

export interface McpStdioServer {
  prepareStdio(stdin: Readable, stdout: Writable, maxBufferSize: number): {
    connect(): Promise<void>;
    close(): Promise<void>;
    onProtocolError(report: (kind: ProtocolErrorKind) => void): void;
  };
}

interface SdkServer extends McpStdioServer, ToolRegistrar {
  registerPreview(uri: string, mimeType: string, html: string): void;
}

export const createSdkServer = (version: string, description: string, instructions: string): SdkServer => {
  const server = new McpServer(
    { name: "blender-chatgpt-mcp", version, description }, { capabilities: { logging: {} }, instructions }
  );
  return {
    registerTool: (name, config, handler) => {
      const { structuredInputDiagnostics, ...sdkConfig } = config;
      if (structuredInputDiagnostics) {
        // The metadata controls discovery only. Keep the existing loose SDK
        // parser so the handler validates the original arguments and reports structured issues.
        const schema = normalizeObjectSchema(config.inputSchema);
        if (!schema) throw new Error("Structured diagnostics require an object input schema.");
        const published = toJsonSchemaCompat(schema, {
          strictUnions: true, pipeStrategy: "input"
        });
        sdkConfig.inputSchema = z.looseObject({}).meta(publishH8Input(name, published));
      }
      if (config.outputSchema === commonOutputSchema) {
        // Zod merges metadata into JSON Schema during discovery. Omit the
        // generated fields on the wire while preserving the SDK's object parser.
        sdkConfig.outputSchema = commonOutputSchema.meta({
          $schema: undefined, properties: undefined, required: undefined, additionalProperties: undefined
        });
      }
      server.registerTool(name, sdkConfig, (args, context) => handler(args, { signal: context.signal }));
    },
    registerPreview: (uri, mimeType, html) => {
      server.registerResource("blender-preview", uri, { mimeType }, (resourceUri) => ({
        contents: [{ uri: resourceUri.href, mimeType, text: html,
          _meta: { ui: { prefersBorder: true, csp: { connectDomains: [], resourceDomains: [] } } } }]
      }));
    },
    prepareStdio: (stdin, stdout, maxBufferSize) => prepareSdkStdio(server, stdin, stdout, maxBufferSize)
  };
};

type ProtocolErrorKind = "input_limit" | "invalid_line" | "transport";

const prepareSdkStdio = (server: McpServer, stdin: Readable, stdout: Writable, maxBufferSize: number) => {
  const transport = new StdioServerTransport(stdin, stdout, { maxBufferSize });
  return {
    connect: () => server.connect(transport),
    close: () => server.close(),
    onProtocolError: (report: (kind: ProtocolErrorKind) => void) => {
      server.server.onerror = (error) => {
        if (error.message.startsWith("ReadBuffer exceeded")) {
          report("input_limit");
          return;
        }
        const invalidLine = error instanceof SyntaxError || error.name === "ZodError" || error.name === "$ZodError";
        report(invalidLine ? "invalid_line" : "transport");
      };
    }
  };
};
