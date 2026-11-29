// Gemeinsamer Zugang der Diagnoseskripte: startet den gebauten STDIO-Einstieg als Kindprozess.
// Übergeben wird nur der PFAD der Token-Datei, nie der Tokenwert.
import { fileURLToPath } from "node:url";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const ENTRY = fileURLToPath(new URL("../../dist/stdio.js", import.meta.url));
const PASSED = [
  "SystemRoot",
  "BLENDER_BRIDGE_URL",
  "BLENDER_COMMAND_TIMEOUT_MS",
  "BLENDER_RENDER_TIMEOUT_MS",
  "LOG_LEVEL"
] as const;

export const connectStdio = async (name: string): Promise<Client> => {
  const tokenFile = process.env.BLENDER_BRIDGE_TOKEN_FILE;
  if (!tokenFile) {
    throw new Error("BLENDER_BRIDGE_TOKEN_FILE is required (path of the protected token file).");
  }
  const env: Record<string, string> = { BLENDER_BRIDGE_TOKEN_FILE: tokenFile };
  for (const key of PASSED) {
    const value = process.env[key];
    if (value !== undefined) {
      env[key] = value;
    }
  }
  const client = new Client({ name, version: "1.0.0" });
  await client.connect(new StdioClientTransport({ command: process.execPath, args: [ENTRY], env, stderr: "inherit" }));
  return client;
};
