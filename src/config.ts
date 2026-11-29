import { z } from "zod";
import { ConfigError } from "./errors.js";
import type { LogLevel } from "./logger.js";

const DEFAULTS = {
  MCP_HOST: "127.0.0.1",
  MCP_PORT: "3000",
  MCP_PATH: "/mcp",
  BLENDER_BRIDGE_URL: "http://127.0.0.1:8765",
  BLENDER_COMMAND_TIMEOUT_MS: "30000",
  BLENDER_RENDER_TIMEOUT_MS: "120000",
  LOG_LEVEL: "info"
} as const;

export interface AppConfig {
  mcpHost: string;
  mcpPort: number;
  mcpPath: string;
  blenderBridgeUrl: URL;
  blenderBridgeToken: string;
  commandTimeoutMs: number;
  renderTimeoutMs: number;
  logLevel: LogLevel;
  unsafeBridgeUrlOverride: boolean;
}

const logLevelSchema = z.enum(["debug", "info", "warn", "error"]);

type IntSetting = "MCP_PORT" | "BLENDER_COMMAND_TIMEOUT_MS" | "BLENDER_RENDER_TIMEOUT_MS";

const parseIntInRange = (name: IntSetting, raw: string | undefined, min: number, max: number): number => {
  const parsed = Number(raw);
  if (!Number.isInteger(parsed) || parsed < min || parsed > max) {
    throw new ConfigError(
      `${name} must be an integer from ${min} through ${max}.`,
      name === "MCP_PORT" ? "port_or_path_invalid" : "timeout_invalid",
      name
    );
  }
  return parsed;
};

export const isLoopbackHost = (host: string): boolean => {
  const normalized = host.replace(/^\[|\]$/g, "").toLowerCase();
  return (
    normalized === "localhost" ||
    normalized === "::1" ||
    normalized === "0:0:0:0:0:0:0:1" ||
    normalized.startsWith("127.")
  );
};

const bridgeUrlError = (message: string): ConfigError =>
  new ConfigError(message, "bridge_url_invalid", "BLENDER_BRIDGE_URL");

/** KF5: nur http://127.0.0.1[:Port]/ ohne Zugangsdaten, Pfad, Query oder Fragment. */
const parseBridgeUrl = (raw: string): URL => {
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    throw bridgeUrlError("BLENDER_BRIDGE_URL must be a valid URL.");
  }
  if (url.protocol !== "http:") {
    throw bridgeUrlError("BLENDER_BRIDGE_URL must use http:// for the local bridge.");
  }
  if (url.hostname !== "127.0.0.1") {
    throw bridgeUrlError("BLENDER_BRIDGE_URL must point at 127.0.0.1.");
  }
  if (url.username !== "" || url.password !== "" || url.pathname !== "/" || /[?#]/.test(url.href)) {
    throw bridgeUrlError("BLENDER_BRIDGE_URL must not contain credentials, a path, a query or a fragment.");
  }
  return url;
};

const parsePath = (path: string): string => {
  if (!path.startsWith("/") || path.includes("\0") || path.includes("?") || path.includes("#")) {
    throw new ConfigError("MCP_PATH must be an absolute HTTP path.", "port_or_path_invalid", "MCP_PATH");
  }
  return path;
};

export const loadConfig = (env: NodeJS.ProcessEnv = process.env): AppConfig => {
  const mcpHost = env.MCP_HOST ?? DEFAULTS.MCP_HOST;
  const mcpPort = parseIntInRange("MCP_PORT", env.MCP_PORT ?? DEFAULTS.MCP_PORT, 1, 65535);
  const mcpPath = parsePath(env.MCP_PATH ?? DEFAULTS.MCP_PATH);
  if (env.BLENDER_ALLOW_UNSAFE_BRIDGE_URL !== undefined) {
    throw new ConfigError(
      "BLENDER_ALLOW_UNSAFE_BRIDGE_URL is no longer supported; remove it.",
      "unsafe_override",
      "BLENDER_ALLOW_UNSAFE_BRIDGE_URL"
    );
  }
  const bridgeUrl = parseBridgeUrl(env.BLENDER_BRIDGE_URL ?? DEFAULTS.BLENDER_BRIDGE_URL);
  const token = env.BLENDER_BRIDGE_TOKEN ?? "";
  if (token.trim().length === 0) {
    throw new ConfigError(
      "BLENDER_BRIDGE_TOKEN is required. Generate it in the Blender add-on preferences.",
      "token_source_missing",
      "BLENDER_BRIDGE_TOKEN"
    );
  }

  const commandTimeoutMs = parseIntInRange(
    "BLENDER_COMMAND_TIMEOUT_MS",
    env.BLENDER_COMMAND_TIMEOUT_MS ?? DEFAULTS.BLENDER_COMMAND_TIMEOUT_MS,
    100,
    300000
  );
  const renderTimeoutMs = parseIntInRange(
    "BLENDER_RENDER_TIMEOUT_MS",
    env.BLENDER_RENDER_TIMEOUT_MS ?? DEFAULTS.BLENDER_RENDER_TIMEOUT_MS,
    1000,
    600000
  );
  const parsedLogLevel = logLevelSchema.safeParse(env.LOG_LEVEL ?? DEFAULTS.LOG_LEVEL);
  if (!parsedLogLevel.success) {
    throw new ConfigError("LOG_LEVEL must be debug, info, warn or error.", "log_level_invalid", "LOG_LEVEL");
  }
  const logLevel = parsedLogLevel.data;

  return {
    mcpHost,
    mcpPort,
    mcpPath,
    blenderBridgeUrl: bridgeUrl,
    blenderBridgeToken: token,
    commandTimeoutMs,
    renderTimeoutMs,
    logLevel,
    unsafeBridgeUrlOverride: false
  };
};
