// Konfigurationsregeln, die nur für den STDIO-Einstieg gelten (KF3, KF4, KF7, KF8, KF10).
// loadConfig bleibt eine Funktion allein der übergebenen Umgebung.
import { isAbsolute } from "node:path";
import { loadConfig, type AppConfig } from "./config.js";
import { ConfigError, type ConfigReason } from "./errors.js";
import { IGNORED_SETTINGS } from "./logger.js";
import { readProtectedTokenFile, type CheckOptions, type TokenFinding } from "./token-file.js";

export const TOKEN_PATTERN = /^[A-Za-z0-9_-]{43,128}$/;

export const SCRUBBED_VARIABLES = [
  "CONTROL_PLANE_API_KEY",
  "OPENAI_API_KEY",
  "OPENAI_ADMIN_KEY",
  "CLOUDFLARED_TUNNEL_TOKEN"
] as const;

/** KF10: Fremde Schlüssel aus der eigenen Umgebung entfernen, ohne sie zu lesen. Kein Schutz vor Prozesszugriff. */
export const scrubEnvironment = (env: NodeJS.ProcessEnv): void => {
  for (const name of SCRUBBED_VARIABLES) {
    delete env[name];
  }
};

const PASSED_TO_CONFIG = ["BLENDER_BRIDGE_URL", "BLENDER_COMMAND_TIMEOUT_MS", "BLENDER_RENDER_TIMEOUT_MS", "LOG_LEVEL"] as const;

export interface ConfigSources {
  token_source: "env" | "file";
  bridge_url_source: "default" | "env";
  command_timeout_source: "default" | "env";
  render_timeout_source: "default" | "env";
  log_level_source: "default" | "env";
  ignored_settings: string[];
}

export interface EntryConfig {
  config: AppConfig;
  sources: ConfigSources;
}

const assertNoEnvironmentProxy = (env: NodeJS.ProcessEnv, execArgv: readonly string[]): void => {
  const message = "Environment proxy support must be off for the local bridge.";
  if (env.NODE_USE_ENV_PROXY !== undefined) {
    throw new ConfigError(message, "env_proxy", "NODE_USE_ENV_PROXY");
  }
  if (execArgv.some((argument) => argument.startsWith("--use-env-proxy"))) {
    throw new ConfigError(message, "env_proxy", "execArgv");
  }
  if (env.NODE_OPTIONS?.includes("--use-env-proxy")) {
    throw new ConfigError(message, "env_proxy", "NODE_OPTIONS");
  }
};

const resolveToken = async (
  env: NodeJS.ProcessEnv,
  check: CheckOptions
): Promise<{ token: string; source: "env" | "file" }> => {
  const direct = env.BLENDER_BRIDGE_TOKEN;
  const file = env.BLENDER_BRIDGE_TOKEN_FILE;
  if (direct !== undefined && file !== undefined) {
    throw new ConfigError(
      "Set exactly one of BLENDER_BRIDGE_TOKEN_FILE or BLENDER_BRIDGE_TOKEN.",
      "token_source_conflict",
      "BLENDER_BRIDGE_TOKEN_FILE"
    );
  }
  const setting = file !== undefined ? "BLENDER_BRIDGE_TOKEN_FILE" : "BLENDER_BRIDGE_TOKEN";
  const badFormat = () => new ConfigError("The bridge token does not have the expected form.", "token_format", setting);
  if (direct !== undefined) {
    if (!TOKEN_PATTERN.test(direct)) {
      throw badFormat();
    }
    return { token: direct, source: "env" };
  }
  if (file === undefined) {
    throw new ConfigError(
      "Set exactly one of BLENDER_BRIDGE_TOKEN_FILE or BLENDER_BRIDGE_TOKEN.",
      "token_source_missing",
      "BLENDER_BRIDGE_TOKEN_FILE"
    );
  }
  if (!isAbsolute(file)) {
    throw new ConfigError("BLENDER_BRIDGE_TOKEN_FILE must be an absolute path.", "token_file_not_absolute", setting);
  }
  const result = await readProtectedTokenFile(file, check);
  if (!result.ok) {
    const finding: TokenFinding = result.findings[0] ?? "ts4";
    const reason: ConfigReason = `token_protection_${finding}`;
    throw new ConfigError("The bridge token file does not pass the protection check.", reason, setting);
  }
  // Höchstens ein abschließender Zeilenumbruch; sonst keine Reparatur.
  const token = result.content.replace(/\r?\n$/, "");
  if (!TOKEN_PATTERN.test(token)) {
    throw badFormat();
  }
  return { token, source: "file" };
};

export const resolveEntryConfig = async (
  env: NodeJS.ProcessEnv,
  execArgv: readonly string[] = process.execArgv,
  check: CheckOptions = {}
): Promise<EntryConfig> => {
  assertNoEnvironmentProxy(env, execArgv);
  if (env.BLENDER_ALLOW_UNSAFE_BRIDGE_URL !== undefined) {
    throw new ConfigError(
      "BLENDER_ALLOW_UNSAFE_BRIDGE_URL is no longer supported; remove it.",
      "unsafe_override",
      "BLENDER_ALLOW_UNSAFE_BRIDGE_URL"
    );
  }
  const { token, source } = await resolveToken(env, check);
  // Alte MCP_*-Werte werden nicht weitergereicht, damit ein geerbter Altwert den Start nicht blockiert (KF8).
  const clean: NodeJS.ProcessEnv = { BLENDER_BRIDGE_TOKEN: token };
  for (const name of PASSED_TO_CONFIG) {
    if (env[name] !== undefined) {
      clean[name] = env[name];
    }
  }
  const from = (name: string): "default" | "env" => (env[name] === undefined ? "default" : "env");
  return {
    config: loadConfig(clean),
    sources: {
      token_source: source,
      bridge_url_source: from("BLENDER_BRIDGE_URL"),
      command_timeout_source: from("BLENDER_COMMAND_TIMEOUT_MS"),
      render_timeout_source: from("BLENDER_RENDER_TIMEOUT_MS"),
      log_level_source: from("LOG_LEVEL"),
      ignored_settings: IGNORED_SETTINGS.filter((name) => env[name] !== undefined)
    }
  };
};
