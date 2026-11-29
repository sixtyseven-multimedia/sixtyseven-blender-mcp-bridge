// Hilfen für Prozessprüfungen: echtes dist/stdio.js als Kindprozess gegen eine Mock-Bridge.
// Nur Fantasie-Tokens, Loopback und Zufallsports.
import { execFileSync, spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import http from "node:http";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { realpathSync } from "node:fs";

export const ROOT = fileURLToPath(new URL("../../", import.meta.url));
export const ENTRY = join(ROOT, "dist", "stdio.js");
export const TOKEN = "FANTASIE_test_token_0123456789_abcdefghijklmnop";
const LIVE_PORTS = new Set([3000, 8765]);

export type BridgeMode = "ok" | "hang" | "bridge_error" | "echo_error" | "unauthorized" | "delay" | "image";

export interface SeenRequest {
  path: string;
  operation?: string;
  id?: string;
  aborted: boolean;
  abortedAt?: number;
}

export interface MockBridge {
  url: string;
  requests: SeenRequest[];
  mode: BridgeMode;
  imageBytes: number;
  close: () => Promise<void>;
}

export const startMockBridge = async (): Promise<MockBridge> => {
  const state: MockBridge = { url: "", requests: [], mode: "ok", imageBytes: 16, close: async () => {} };
  const server = http.createServer((req, res) => {
    const chunks: Buffer[] = [];
    const seen: SeenRequest = { path: req.url ?? "", aborted: false };
    state.requests.push(seen);
    res.on("close", () => {
      if (!res.writableFinished) {
        seen.aborted = true;
        seen.abortedAt = Date.now();
      }
    });
    req.on("data", (chunk: Buffer) => chunks.push(chunk));
    req.on("end", () => {
      const text = Buffer.concat(chunks).toString("utf8");
      const body = (text ? JSON.parse(text) : {}) as { request_id?: string; operation?: string };
      if (body.operation) seen.operation = body.operation;
      if (body.request_id) seen.id = body.request_id;
      const send = (status: number, payload: unknown) => {
        res.writeHead(status, { "content-type": "application/json" });
        res.end(JSON.stringify(payload));
      };
      const ok = () =>
        send(200, {
          ok: true,
          request_id: body.request_id,
          result:
            state.mode === "image"
              ? { mime_type: "image/png", image_base64: "A".repeat(state.imageBytes), width: 1, height: 1, byte_size: 1 }
              : { name: "Mock" },
          warnings: []
        });
      if (state.mode === "hang") return;
      if (state.mode === "delay") {
        setTimeout(ok, 150);
        return;
      }
      if (state.mode === "unauthorized") {
        send(401, { ok: false, request_id: body.request_id, error: { code: "AUTH_INVALID", message: "Authentication failed.", details: {} } });
        return;
      }
      if (state.mode === "bridge_error" || state.mode === "echo_error") {
        const echo = state.mode === "echo_error" ? (req.headers.authorization ?? "") : "";
        send(409, {
          ok: false,
          request_id: body.request_id,
          error: { code: "OBJECT_NOT_FOUND", message: `Mock error. ${echo}`, details: { echo } }
        });
        return;
      }
      ok();
    });
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address() as AddressInfo;
  if (LIVE_PORTS.has(port)) throw new Error("refusing live port");
  state.url = `http://127.0.0.1:${port}`;
  state.close = () =>
    new Promise<void>((resolve) => {
      server.closeAllConnections();
      server.close(() => resolve());
    });
  return state;
};

/** Nur das Nötige aus der Testumgebung; nichts wird pauschal geerbt. */
export const baseEnv = (extra: Record<string, string> = {}): Record<string, string> => {
  const env: Record<string, string> = {};
  for (const name of ["SystemRoot", "PATH", "TEMP", "TMP", "HOME"]) {
    const value = process.env[name];
    if (value !== undefined) env[name] = value;
  }
  return { ...env, ...extra };
};

export interface RpcMessage {
  jsonrpc: string;
  id?: number | string;
  result?: Record<string, unknown> & { isError?: boolean; structuredContent?: Record<string, unknown> };
  error?: unknown;
}

export interface Child {
  proc: ChildProcessWithoutNullStreams;
  stdoutText: () => string;
  stderrText: () => string;
  stdoutLines: () => string[];
  logs: () => Record<string, unknown>[];
  send: (...messages: unknown[]) => void;
  write: (text: string) => void;
  reply: (id: number | string, timeoutMs?: number) => Promise<RpcMessage | undefined>;
  initialize: () => Promise<RpcMessage | undefined>;
  call: (id: number | string, name: string, args?: unknown) => void;
  endStdin: () => void;
  exited: (timeoutMs: number) => Promise<number | null | "running">;
  kill: () => void;
}

export const until = async (condition: () => boolean, timeoutMs = 5000): Promise<boolean> => {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (condition()) return true;
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
  return condition();
};

const parse = (line: string): RpcMessage | undefined => {
  try {
    const value = JSON.parse(line) as RpcMessage;
    return value.jsonrpc === "2.0" ? value : undefined;
  } catch {
    return undefined;
  }
};

export const startChild = (
  env: Record<string, string>,
  options: { cwd?: string; nodeArgs?: string[]; readStdout?: boolean } = {}
): Child => {
  const proc = spawn(process.execPath, [...(options.nodeArgs ?? []), ENTRY], {
    env,
    cwd: options.cwd ?? ROOT,
    stdio: ["pipe", "pipe", "pipe"],
    windowsHide: true
  });
  const out: Buffer[] = [];
  const err: Buffer[] = [];
  if (options.readStdout !== false) proc.stdout.on("data", (chunk: Buffer) => out.push(chunk));
  proc.stderr.on("data", (chunk: Buffer) => err.push(chunk));
  proc.stdin.on("error", () => {});
  let code: number | null | "running" = "running";
  proc.on("exit", (value) => {
    code = value;
  });
  const stdoutText = () => Buffer.concat(out).toString("utf8");
  const stderrText = () => Buffer.concat(err).toString("utf8");
  const stdoutLines = () => stdoutText().split("\n").filter((line) => line !== "");
  const write = (text: string) => {
    proc.stdin.write(text);
  };
  const send = (...messages: unknown[]) => write(messages.map((m) => `${JSON.stringify(m)}\n`).join(""));
  const reply = async (id: number | string, timeoutMs = 5000) => {
    const find = () => stdoutLines().map(parse).find((m) => m?.id === id);
    await until(() => find() !== undefined, timeoutMs);
    return find();
  };
  return {
    proc,
    stdoutText,
    stderrText,
    stdoutLines,
    logs: () =>
      stderrText()
        .split("\n")
        .filter((line) => line.startsWith("{"))
        .map((line) => JSON.parse(line) as Record<string, unknown>),
    send,
    write,
    reply,
    initialize: async () => {
      send({
        jsonrpc: "2.0",
        id: "init",
        method: "initialize",
        params: { protocolVersion: "2025-11-25", capabilities: {}, clientInfo: { name: "t", version: "1" } }
      });
      const result = await reply("init");
      send({ jsonrpc: "2.0", method: "notifications/initialized" });
      return result;
    },
    call: (id, name, args = {}) => send({ jsonrpc: "2.0", id, method: "tools/call", params: { name, arguments: args } }),
    endStdin: () => proc.stdin.end(),
    exited: async (timeoutMs) => {
      await until(() => code !== "running", timeoutMs);
      // Restliche Ausgaben abwarten.
      if (code !== "running") await new Promise((resolve) => setTimeout(resolve, 50));
      return code;
    },
    kill: () => {
      if (code === "running") proc.kill("SIGKILL");
    }
  };
};

/** Verfahren O2: roh, Base64, Base64url, Hex, URL-kodiert, jedes 12-Zeichen-Fenster, Kleinschreibung. */
export const leaks = (haystack: string, secret: string): boolean => {
  const variants = [
    secret,
    Buffer.from(secret).toString("base64"),
    Buffer.from(secret).toString("base64url"),
    Buffer.from(secret).toString("hex"),
    encodeURIComponent(secret)
  ];
  for (let i = 0; i + 12 <= secret.length; i++) variants.push(secret.slice(i, i + 12));
  const lower = haystack.toLowerCase();
  return variants.some((v) => haystack.includes(v) || lower.includes(v.toLowerCase()));
};

const systemTool = (name: string) => join(process.env.SystemRoot ?? "C:\\Windows", "System32", name);
export const icacls = (...args: string[]) => execFileSync(systemTool("icacls.exe"), args, { stdio: "pipe" });
export const currentSid = (): string =>
  /"(S-1-5-21-[\d-]+)"/.exec(execFileSync(systemTool("whoami.exe"), ["/user", "/fo", "csv", "/nh"], { encoding: "latin1" }))![1]!;

export interface Vault {
  dir: string;
  folder: (name: string) => string;
  file: (folder: string, content?: string) => string;
  cleanup: () => void;
}

/** Eigens eingeschränkter Wegwerfordner nach dem Verfahren aus Vertrag 4.1. */
export const createVault = (): Vault => {
  const dir = realpathSync.native(mkdtempSync(join(tmpdir(), "bridge-vault-")));
  if (process.platform === "win32") {
    icacls(dir, "/inheritance:r", "/grant:r", `*${currentSid()}:(OI)(CI)F`, "*S-1-5-18:(OI)(CI)F");
  } else {
    chmodSync(dir, 0o700);
  }
  return {
    dir,
    folder: (name) => {
      const path = join(dir, name);
      mkdirSync(path, { recursive: true });
      if (process.platform !== "win32") chmodSync(path, 0o700);
      return path;
    },
    file: (folder, content = TOKEN) => {
      const path = join(folder, "token.txt");
      writeFileSync(path, content, { mode: 0o600 });
      return path;
    },
    cleanup: () => {
      if (process.platform === "win32") {
        try {
          icacls(dir, "/reset", "/T", "/C", "/L", "/Q");
        } catch {
          // Das Löschen unten zeigt, ob etwas übrig bleibt.
        }
      }
      rmSync(dir, { recursive: true, force: true });
    }
  };
};
