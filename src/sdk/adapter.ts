import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import type { Readable, Writable } from "node:stream";
import type { z } from "zod";
import type { ToolAnnotations, ToolHandler } from "../tools/common.js";

export interface ToolRegistrar {
  registerTool(name: string, config: {
    title: string;
    description: string;
    inputSchema: z.ZodType<unknown>;
    outputSchema: z.ZodType<unknown>;
    annotations: ToolAnnotations;
    _meta?: Record<string, unknown>;
  }, handler: ToolHandler): unknown;
}

export const createSdkServer = (version: string, description: string) =>
  new McpServer({ name: "blender-chatgpt-mcp", version, description }, { capabilities: { logging: {} } });

export const sdkToolRegistrar = (server: McpServer): ToolRegistrar => ({
  registerTool: (name, config, handler) =>
    server.registerTool(name, config, (args, context) => handler(args, { signal: context.signal }))
});

export const registerSdkPreview = (server: McpServer, uri: string, mimeType: string, html: string) => {
  server.registerResource("blender-preview", uri, { mimeType }, (resourceUri) => ({
    contents: [{ uri: resourceUri.href, mimeType, text: html,
      _meta: { ui: { prefersBorder: true, csp: { connectDomains: [], resourceDomains: [] } } } }]
  }));
};

type ProtocolErrorKind = "input_limit" | "invalid_line" | "transport";

export const prepareSdkStdio = (server: McpServer, stdin: Readable, stdout: Writable, maxBufferSize: number) => {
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
