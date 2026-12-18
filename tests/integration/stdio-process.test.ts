// Prozessprüfungen T01 bis T19 und T25 bis T27 am gebauten dist/stdio.js (vorher "npm run build").
// Erwartungen stammen aus dem Umsetzungsvertrag, nicht aus dem Prüfling.
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import http from "node:http";
import type { AddressInfo } from "node:net";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  baseEnv,
  createVault,
  HARNESS_CEILING_MS,
  leaks,
  startChild,
  startMockBridge,
  TOKEN,
  until,
  type Child,
  type MockBridge,
  type Vault
} from "../helpers/stdio.js";
import { LOG_ALLOWLIST } from "../../src/logger.js";

vi.setConfig({ testTimeout: 60000 });

let bridge: MockBridge;
let vault: Vault;
const children: Child[] = [];

beforeEach(async () => {
  bridge = await startMockBridge();
  vault = createVault();
});
afterEach(async () => {
  for (const child of children.splice(0)) child.kill();
  await bridge.close();
  vault.cleanup();
});

const env = (extra: Record<string, string> = {}) =>
  baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_BRIDGE_URL: bridge.url, ...extra });

const start = (extra: Record<string, string> = {}, options: Parameters<typeof startChild>[1] = {}, full?: Record<string, string>) => {
  const child = startChild(full ?? env(extra), options);
  children.push(child);
  return child;
};

const ready = async (child: Child) => {
  expect((await child.initialize())?.result).toBeDefined();
  return child;
};

const eventsOf = (child: Child, event: string) => child.logs().filter((entry) => entry.event === event);

const isMcpLine = (line: string) => {
  try {
    return (JSON.parse(line) as { jsonrpc?: string }).jsonrpc === "2.0";
  } catch {
    return false;
  }
};

/**
 * Vorlademodul, das erst auf Zuruf des Tests handelt: sobald die Auslösedatei existiert. So hängt nichts
 * davon ab, wie schnell der Prozess lädt.
 */
const onDemandModule = (name: string, action: string) => {
  const trigger = join(vault.dir, `${name}.trigger`);
  const path = join(vault.dir, `${name}.mjs`);
  writeFileSync(
    path,
    `import { existsSync, writeFileSync } from "node:fs";
const timer = setInterval(() => {
  if (!existsSync(${JSON.stringify(trigger)})) return;
  clearInterval(timer);
  ${action}
}, 10);
timer.unref();
`
  );
  return { nodeArgs: ["--import", pathToFileURL(path).href], fire: () => writeFileSync(trigger, "") };
};

/** Löst einen Fehler mit dem Testwert in der Meldung aus. */
const faultModule = (marker: string) => onDemandModule("fault", `throw new TypeError(${JSON.stringify(marker)});`);

const expectRefused = async (child: Child, reason?: string) => {
  // Auf das erste von zwei Ereignissen warten: Prozessende oder angenommene Konfiguration.
  await until(() => child.closed() || eventsOf(child, "config_loaded").length > 0);
  if (eventsOf(child, "config_loaded").length > 0) {
    throw new Error(`configuration was accepted (config_loaded) although a refusal was expected: ${reason ?? "any reason"}`);
  }
  expect(await child.exited(0)).toBe(1);
  expect(child.stdoutText()).toBe("");
  const refused = eventsOf(child, "config_refused");
  expect(refused).toHaveLength(1);
  if (reason) expect(refused[0]?.reason).toBe(reason);
};

/**
 * Zwei vollständige weitere Aufrufe nach einem Beobachtungsfenster. Eine unerlaubte Wirkung, die erst beim
 * nächsten Eingang oder Aufruf eintritt, liegt dann vor. Eine nur zeitlich verzögerte Wirkung, die später
 * als Fenster und diese Aufrufe eintritt, kann damit nicht ausgeschlossen werden.
 */
const laterRoundTrips = async (child: Child) => {
  bridge.mode = "ok";
  for (const id of [101, 102]) {
    child.call(id, "blender_get_status");
    expect((await child.reply(id)).result?.structuredContent?.ok).toBe(true);
  }
};

/** Das Testlimit der Blöcke liegt über der Obergrenze des Prüfgerüsts; es ist keine Produktanforderung. */
const BLOCK = { timeout: 90000 };

// The released product version comes from package.json, never from a literal (audit R01).
const RELEASE_VERSION = (JSON.parse(readFileSync(new URL("../../package.json", import.meta.url), "utf8")) as { version: string }).version;

describe("stdio protocol channel", BLOCK, () => {
  it("T01 writes only MCP JSON-RPC lines to stdout in every situation", async () => {
    const child = await ready(start());
    child.call(1, "blender_get_status");
    expect((await child.reply(1))?.result?.structuredContent?.ok).toBe(true);
    bridge.mode = "bridge_error";
    child.call(2, "blender_get_object", { name: "X" });
    expect((await child.reply(2))?.result?.isError).toBe(true);
    child.call(3, "blender_get_object", {});
    expect(await child.reply(3)).toBeDefined();
    child.write("das ist keine MCP-Zeile\n");
    child.call(4, "blender_get_status");
    expect(await child.reply(4)).toBeDefined();
    child.endStdin();
    expect(await child.exited(3000)).not.toBe("running");
    expect(child.stdoutLines().filter((line) => !isMcpLine(line))).toEqual([]);
    expect(eventsOf(child, "bridge_command").length).toBeGreaterThan(0);

    const refused = start({ BLENDER_BRIDGE_URL: "http://localhost:1" });
    await expectRefused(refused);

    const fault = faultModule("boom");
    const broken = await ready(start({}, { nodeArgs: fault.nodeArgs }));
    fault.fire();
    expect(await broken.exited(5000)).toBe(1);
    expect(eventsOf(broken, "fatal")).toHaveLength(1);
    expect(broken.stdoutLines().filter((line) => !isMcpLine(line))).toEqual([]);
  });

  it("T02 ignores a hostile .env and package.json in the working directory", async () => {
    const cwd = vault.folder("fremd");
    writeFileSync(join(cwd, ".env"), "BLENDER_BRIDGE_URL=http://127.0.0.1:1\nLOG_LEVEL=error\n");
    writeFileSync(join(cwd, "package.json"), JSON.stringify({ version: "9.9.9" }));
    const full = baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_BRIDGE_URL: bridge.url });
    const child = start({}, { cwd }, full);
    const init = await child.initialize();
    expect((init?.result as { serverInfo?: { version?: string } }).serverInfo?.version).toBe(RELEASE_VERSION);
    child.call(1, "blender_get_status");
    expect((await child.reply(1))?.result?.structuredContent?.ok).toBe(true);
    expect(eventsOf(child, "startup")[0]?.version).toBe(RELEASE_VERSION);
  });

  it("T03 accepts only http://127.0.0.1 as bridge address", async () => {
    for (const url of [
      "http://127.attacker.example:8765",
      "http://localhost:8765",
      "http://[::1]:8765",
      "http://user:pw@127.0.0.1:8765",
      "http://127.0.0.1:8765/pfad",
      "http://127.0.0.1:8765/?q=1",
      "http://127.0.0.1:8765/#f",
      "https://127.0.0.1:8765",
      "http://127.0.0.2:8765",
      "kein-url"
    ]) {
      await expectRefused(start({ BLENDER_BRIDGE_URL: url }), "bridge_url_invalid");
    }
    const child = await ready(start({ BLENDER_BRIDGE_URL: `${bridge.url}/` }));
    child.call(1, "blender_get_status");
    expect((await child.reply(1))?.result?.structuredContent?.ok).toBe(true);
  });

  it("T04 follows no redirect, neither same nor foreign origin", async () => {
    let targetHits = 0;
    const target = http.createServer((_req, res) => {
      targetHits++;
      res.end("{}");
    });
    await new Promise<void>((resolve) => target.listen(0, "127.0.0.1", resolve));
    const foreign = `http://127.0.0.1:${(target.address() as AddressInfo).port}/ziel`;
    let status = 301;
    let location = "";
    let sameOriginHits = 0;
    const redirector = http.createServer((req, res) => {
      if (req.url === "/ziel") sameOriginHits++;
      res.writeHead(status, { location });
      res.end();
    });
    await new Promise<void>((resolve) => redirector.listen(0, "127.0.0.1", resolve));
    const child = await ready(start({ BLENDER_BRIDGE_URL: `http://127.0.0.1:${(redirector.address() as AddressInfo).port}` }));
    let id = 0;
    for (status of [301, 302, 303, 307, 308]) {
      for (location of ["/ziel", foreign]) {
        child.call(++id, "blender_create_primitive", { primitive_type: "cube", name: "A" });
        expect((await child.reply(id))?.result?.isError).toBe(true);
      }
    }
    expect(targetHits).toBe(0);
    expect(sameOriginHits).toBe(0);
    target.close();
    redirector.close();
    const direct = await ready(start());
    direct.call(1, "blender_get_status");
    expect((await direct.reply(1))?.result?.structuredContent?.ok).toBe(true);
  });

  it("T05 refuses environment proxy support and works without it", async () => {
    await expectRefused(start({ NODE_USE_ENV_PROXY: "1" }), "env_proxy");
    await expectRefused(start({ NODE_USE_ENV_PROXY: "0" }), "env_proxy");
    const child = await ready(start({ HTTP_PROXY: "http://127.0.0.1:9", http_proxy: "http://127.0.0.1:9" }));
    child.call(1, "blender_get_status");
    expect((await child.reply(1))?.result?.structuredContent?.ok).toBe(true);
  });

  it("T06 takes the token from exactly one source and never prints it", async () => {
    const folder = vault.folder("t06");
    const file = vault.file(folder, `${TOKEN}\n`);
    const withFile = baseEnv({ BLENDER_BRIDGE_TOKEN_FILE: file, BLENDER_BRIDGE_URL: bridge.url });
    const good = await ready(start({}, {}, withFile));
    good.call(1, "blender_get_status");
    expect((await good.reply(1))?.result?.structuredContent?.ok).toBe(true);
    expect(eventsOf(good, "config_loaded")[0]?.token_source).toBe("file");

    const none = baseEnv({ BLENDER_BRIDGE_URL: bridge.url });
    const cases: [Record<string, string>, string][] = [
      [{ ...withFile, BLENDER_BRIDGE_TOKEN: TOKEN }, "token_source_conflict"],
      [none, "token_source_missing"],
      [{ ...none, BLENDER_BRIDGE_TOKEN_FILE: "token.txt" }, "token_file_not_absolute"],
      [{ ...none, BLENDER_BRIDGE_TOKEN_FILE: join(folder, "fehlt.txt") },
        process.platform === "win32" ? "token_protection_ts6" : "token_protection_ts4"],
      [{ ...none, BLENDER_BRIDGE_TOKEN: "zu-kurz" }, "token_format"],
      [{ ...none, BLENDER_BRIDGE_TOKEN: `${TOKEN} ` }, "token_format"]
    ];
    const printed: string[] = [good.stderrText()];
    for (const [full, reason] of cases) {
      const child = start({}, { cwd: folder }, full);
      await expectRefused(child, reason);
      printed.push(child.stderrText());
    }
    for (const content of ["", `${TOKEN}\n\n`, ` ${TOKEN}`, `${String.fromCharCode(0xfeff)}${TOKEN}`]) {
      const child = start({}, {}, { ...none, BLENDER_BRIDGE_TOKEN_FILE: vault.file(vault.folder("form"), content) });
      await expectRefused(child, "token_format");
      printed.push(child.stderrText());
    }
    expect(leaks(printed.join("\n"), TOKEN)).toBe(false);
  }, 90000);

  it("T07 keeps stderr within the allowlist and never leaks the token", async () => {
    expect(leaks(`x ${Buffer.from(TOKEN).toString("hex")} y`, TOKEN)).toBe(true);
    const check = (child: Child) => {
      for (const line of child.stderrText().split("\n").filter((l) => l !== "")) {
        const entry = JSON.parse(line) as Record<string, unknown>;
        const allowed = LOG_ALLOWLIST[entry.event as string];
        expect(allowed, line).toBeDefined();
        const extra = Object.keys(entry).filter((k) => !["timestamp", "level", "event", "instance"].includes(k) && !(k in allowed!));
        expect(extra, line).toEqual([]);
        for (const [key, value] of Object.entries(entry)) {
          if (allowed![key]) expect(allowed![key](value), line).toBe(true);
        }
      }
      expect(leaks(child.stderrText(), TOKEN)).toBe(false);
    };
    bridge.mode = "echo_error";
    const child = await ready(start());
    child.call(1, "blender_get_object", { name: "X" });
    await child.reply(1);
    child.write(`kaputt ${TOKEN}\n`);
    child.write(`{"jsonrpc":"2.0","method":"x","params":{"t":"${TOKEN}"\n`);
    await until(() => eventsOf(child, "protocol_error").length >= 2);
    child.endStdin();
    expect(await child.exited(3000)).not.toBe("running");
    expect(eventsOf(child, "bridge_command")).toHaveLength(1);
    expect(eventsOf(child, "protocol_error").map((e) => e.kind)).toContain("invalid_line");
    check(child);

    const fault = faultModule(`geheim ${TOKEN}`);
    const broken = await ready(start({}, { nodeArgs: fault.nodeArgs }));
    fault.fire();
    expect(await broken.exited(5000)).not.toBe("running");
    expect(eventsOf(broken, "fatal")[0]?.error_class).toBe("TypeError");
    check(broken);
  });

  it("T08 processes input below the limit and ends above 32 MiB", async () => {
    const child = await ready(start());
    child.call(1, "blender_get_object", { name: "a".repeat(32 * 1024 * 1024 - 2048) });
    expect(await child.reply(1)).toBeDefined();
    child.call(2, "blender_get_status");
    expect((await child.reply(2))?.result?.structuredContent?.ok).toBe(true);
    child.write("a".repeat(32 * 1024 * 1024 + 4096));
    expect(await child.exited(HARNESS_CEILING_MS)).toBe(1);
    expect(eventsOf(child, "protocol_error").map((e) => e.kind)).toContain("input_limit");
    expect(eventsOf(child, "shutdown_complete")[0]?.reason).toBe("input_limit");
  });

  it("T09 drops a garbage line and keeps serving in the same process", async () => {
    const child = await ready(start());
    child.write("{ kein json\n\n[]\n");
    child.call(1, "blender_get_status");
    expect((await child.reply(1))?.result?.structuredContent?.ok).toBe(true);
    expect(await child.exited(300)).toBe("running");
    expect(eventsOf(child, "startup")).toHaveLength(1);
    await laterRoundTrips(child);
    expect(eventsOf(child, "shutdown_started")).toEqual([]);
    expect(eventsOf(child, "startup")).toHaveLength(1);
    expect(await child.exited(0)).toBe("running");
  });

  it("T10 refuses every invalid configuration without output or bridge contact", async () => {
    const cases: Record<string, string>[] = [
      { BLENDER_COMMAND_TIMEOUT_MS: "1" },
      { BLENDER_RENDER_TIMEOUT_MS: "x" },
      { LOG_LEVEL: "laut" },
      { BLENDER_BRIDGE_URL: "http://localhost:8765" },
      { BLENDER_ALLOW_UNSAFE_BRIDGE_URL: "0" },
      { BLENDER_BRIDGE_TOKEN: "kurz" }
    ];
    for (const extra of cases) {
      const child = start(extra);
      child.call(1, "blender_get_status");
      await expectRefused(child);
    }
    expect(bridge.requests).toHaveLength(0);
  });
});

describe("stdio lifecycle and cancellation", BLOCK, () => {
  it("T11 ends with exit 0 within 2 s when idle stdin ends", async () => {
    const child = await ready(start());
    const started = Date.now();
    child.endStdin();
    expect(await child.exited(2000)).toBe(0);
    expect(Date.now() - started).toBeLessThan(2000);
    expect(eventsOf(child, "shutdown_complete")[0]).toMatchObject({ reason: "stdin_end", forced: false });
  });

  it("T12 aborts a hanging request when stdin ends", async () => {
    bridge.mode = "hang";
    const child = await ready(start());
    child.call(1, "blender_create_primitive", { primitive_type: "cube", name: "A" });
    expect(await until(() => bridge.requests.length === 1 && bridge.requests[0]!.operation !== undefined)).toBe(true);
    child.endStdin();
    expect(await child.exited(2000)).toBe(0);
    expect(await until(() => bridge.requests[0]!.aborted, 1000)).toBe(true);
    const events = child.logs();
    const cancelled = events.findIndex((e) => e.event === "bridge_command" && e.outcome === "cancelled");
    const complete = events.findIndex((e) => e.event === "shutdown_complete");
    expect(cancelled).toBeGreaterThanOrEqual(0);
    expect(cancelled).toBeLessThan(complete);
    expect(events[complete]).toMatchObject({ forced: false, aborted: 1 });
  });

  it("T14 ends within 2 s although stdout is not read", async () => {
    bridge.mode = "image";
    bridge.imageBytes = 3 * 1024 * 1024;
    const child = start({}, { readStdout: false });
    child.send({ jsonrpc: "2.0", id: 0, method: "initialize", params: { protocolVersion: "2025-11-25", capabilities: {}, clientInfo: { name: "t", version: "1" } } });
    for (let id = 1; id <= 3; id++) child.call(id, "blender_render_preview", {});
    expect(await until(() => eventsOf(child, "bridge_command").length === 3)).toBe(true);
    const started = Date.now();
    child.endStdin();
    // Vertrag T14: "Ende binnen 2 s (forced erlaubt)". Beim erzwungenen Ende meldet Windows Exitcode 1;
    // der Grund bleibt im Log erkennbar.
    expect(await child.exited(2000)).not.toBe("running");
    expect(Date.now() - started).toBeLessThan(2000);
    expect(eventsOf(child, "shutdown_complete")[0]).toMatchObject({ reason: "stdin_end", forced: true });
  });

  it("T15 cancels a hanging write call without a reply and without a retry", async () => {
    bridge.mode = "hang";
    const child = await ready(start());
    child.call(7, "blender_create_primitive", { primitive_type: "cube", name: "A" });
    expect(await until(() => bridge.requests.length === 1)).toBe(true);
    const sent = Date.now();
    child.send({ jsonrpc: "2.0", method: "notifications/cancelled", params: { requestId: 7 } });
    expect(await until(() => bridge.requests[0]!.aborted, 500)).toBe(true);
    expect(bridge.requests[0]!.abortedAt! - sent).toBeLessThan(500);
    expect(await child.replyWithin(7, 600)).toBeUndefined();
    expect(bridge.requests).toHaveLength(1);
    expect(eventsOf(child, "bridge_command").map((e) => e.outcome)).toEqual(["cancelled"]);
    await laterRoundTrips(child);
    expect(child.peekReply(7)).toBeUndefined();
    expect(bridge.requests.map((r) => r.operation)).toEqual(["create_primitive", "get_status", "get_status"]);
  });

  it("T17 sends nothing when call and cancel arrive in one write", async () => {
    const child = await ready(start());
    child.send(
      { jsonrpc: "2.0", id: 7, method: "tools/call", params: { name: "blender_create_primitive", arguments: { primitive_type: "cube", name: "A" } } },
      { jsonrpc: "2.0", method: "notifications/cancelled", params: { requestId: 7 } }
    );
    expect(await child.replyWithin(7, 600)).toBeUndefined();
    expect(bridge.requests).toHaveLength(0);
    await laterRoundTrips(child);
    expect(child.peekReply(7)).toBeUndefined();
    expect(bridge.requests.map((r) => r.operation)).toEqual(["get_status", "get_status"]);
  });

  it("T18 reports a command timeout as before and logs it as timeout", async () => {
    bridge.mode = "delay";
    const positive = await ready(start({ BLENDER_COMMAND_TIMEOUT_MS: "2000" }));
    positive.call(1, "blender_create_primitive", { primitive_type: "cube", name: "A" });
    expect((await positive.reply(1))?.result?.structuredContent?.ok).toBe(true);
    bridge.mode = "hang";
    const child = await ready(start({ BLENDER_COMMAND_TIMEOUT_MS: "150" }));
    child.call(1, "blender_create_primitive", { primitive_type: "cube", name: "A" });
    const reply = await child.reply(1);
    expect((reply?.result?.structuredContent?.error as { code?: string }).code).toBe("COMMAND_TIMEOUT");
    expect(eventsOf(child, "bridge_command").map((e) => e.outcome)).toEqual(["timeout"]);
  });

  // Offener Befund OF-1: Zustandsfeststellung, kein Gütemerkmal. Schlägt er an, wird OF-1 neu bewertet.
  it("T19 OF-1: a cancel for request id 0 has no effect, for id 7 it works", async () => {
    bridge.mode = "delay";
    const child = await ready(start());
    child.call(0, "blender_create_primitive", { primitive_type: "cube", name: "A" });
    expect(await until(() => bridge.requests.length === 1)).toBe(true);
    child.send({ jsonrpc: "2.0", method: "notifications/cancelled", params: { requestId: 0 } });
    // Eines von zwei Ereignissen: die Antwort, oder der Abbruch an der Gegenstelle (dann wäre OF-1 behoben).
    await until(() => child.peekReply(0) !== undefined || bridge.requests[0]!.aborted);
    expect(bridge.requests[0]!.aborted).toBe(false);
    expect(child.peekReply(0)).toBeDefined();
    bridge.mode = "hang";
    child.call(7, "blender_create_primitive", { primitive_type: "cube", name: "B" });
    expect(await until(() => bridge.requests.length === 2)).toBe(true);
    child.send({ jsonrpc: "2.0", method: "notifications/cancelled", params: { requestId: 7 } });
    expect(await until(() => bridge.requests[1]!.aborted, 1000)).toBe(true);
    expect(await child.replyWithin(7, 300)).toBeUndefined();
    await laterRoundTrips(child);
    expect(child.peekReply(7)).toBeUndefined();
  });

  it("T21 keeps no state per connection or client capability", async () => {
    const child = await ready(start());
    child.call(1, "blender_get_status");
    const first = await child.reply(1);
    child.send({ jsonrpc: "2.0", id: "again", method: "initialize", params: { protocolVersion: "2025-11-25", capabilities: { sampling: {}, roots: {} }, clientInfo: { name: "zweiter", version: "2" } } });
    expect((await child.reply("again"))?.result).toBeDefined();
    const before = bridge.requests.length;
    child.call(5, "blender_get_status");
    const second = await child.reply(5);
    const shape = (m: typeof first) => Object.keys(m?.result?.structuredContent ?? {}).sort();
    expect(shape(second)).toEqual(shape(first));
    expect(second?.result?.structuredContent?.ok).toBe(true);
    child.send({ jsonrpc: "2.0", id: 5, method: "tools/call", params: { name: "blender_get_status", arguments: {} } });
    expect(await until(() => bridge.requests.length === before + 2)).toBe(true);
    expect(new Set(bridge.requests.map((r) => r.id)).size).toBe(bridge.requests.length);
  });

  it.runIf(process.platform === "win32")("T25 opens no listener (port query by process id)", async () => {
    const netstat = () => execFileSync(join(process.env.SystemRoot!, "System32", "netstat.exe"), ["-ano", "-p", "tcp"], { encoding: "latin1" });
    const listeners = (pid: number) =>
      netstat()
        .split(/\r?\n/)
        .map((line) => line.trim().split(/\s+/))
        .filter((parts) => parts.length === 5 && parts[2] === "0.0.0.0:0" && Number(parts[4]) === pid).length;
    const control = http.createServer();
    await new Promise<void>((resolve) => control.listen(0, "127.0.0.1", resolve));
    expect(listeners(process.pid)).toBeGreaterThan(0);
    control.close();
    const child = await ready(start());
    child.call(1, "blender_get_status");
    await child.reply(1);
    expect(listeners(child.proc.pid!)).toBe(0);
  });

  it("T26 reports reachable, rejected and unreachable bridge states", async () => {
    const code = async (child: Child, id: number) => {
      child.call(id, "blender_get_status");
      const content = (await child.reply(id))?.result?.structuredContent as { ok: boolean; error?: { code: string } };
      return content.ok ? "ok" : content.error?.code;
    };
    const child = await ready(start());
    expect(await code(child, 1)).toBe("ok");
    bridge.mode = "unauthorized";
    expect(await code(child, 2)).toBe("AUTH_INVALID");
    await bridge.close();
    expect(await code(child, 3)).toBe("BRIDGE_UNAVAILABLE");
  });

  it("T27 refuses the unsafe override and drops foreign keys from its environment", async () => {
    await expectRefused(start({ BLENDER_ALLOW_UNSAFE_BRIDGE_URL: "1" }), "unsafe_override");
    const report = join(vault.dir, "env.json");
    const probe = onDemandModule("env", `writeFileSync(${JSON.stringify(report)}, JSON.stringify(Object.keys(process.env)));`);
    const names = ["CONTROL_PLANE_API_KEY", "OPENAI_API_KEY", "OPENAI_ADMIN_KEY", "CLOUDFLARED_TUNNEL_TOKEN"];
    const secrets = Object.fromEntries(names.map((n, i) => [n, `FANTASIE_fremder_schluessel_${i}_qrstuvwxyz`]));
    const child = await ready(start({ ...secrets, MCP_PORT: "unsinn" }, { nodeArgs: probe.nodeArgs }));
    probe.fire();
    const read = () => {
      try {
        return JSON.parse(readFileSync(report, "utf8")) as string[];
      } catch {
        return undefined;
      }
    };
    expect(await until(() => read() !== undefined)).toBe(true);
    const present = read()!;
    expect(present.filter((n) => names.includes(n))).toEqual([]);
    expect(present).toContain("BLENDER_BRIDGE_TOKEN");
    // Negativtest: Der geerbte Altwert MCP_PORT=unsinn hat den Start nicht blockiert und wird nicht mehr gemeldet.
    expect(eventsOf(child, "config_loaded")).toHaveLength(1);
    expect(eventsOf(child, "config_loaded")[0]).not.toHaveProperty("ignored_settings");
    for (const value of Object.values(secrets)) expect(leaks(child.stderrText() + child.stdoutText(), value)).toBe(false);
  });
});
