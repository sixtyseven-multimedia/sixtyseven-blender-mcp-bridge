// T28: Schutz der Token-Datei (TS1 bis TS8). Echte Rechte nur in eigenen Wegwerfordnern.
import { execFileSync } from "node:child_process";
import { chmodSync, existsSync, symlinkSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  collectorEnvironment,
  decideWindowsFacts,
  isCanonicalWindowsPath,
  readProtectedTokenFile,
  type WindowsFacts
} from "../../src/token-file.js";
import { createVault, currentSid, icacls, leaks, TOKEN, type Vault } from "../helpers/stdio.js";

const windows = process.platform === "win32";
let vault: Vault;
beforeEach(() => {
  vault = createVault();
});
afterEach(() => {
  vault.cleanup();
});

const ME = "S-1-5-21-1-2-3-1001";
const good = (): WindowsFacts => {
  const object = () => ({
    owner: ME,
    daclPresent: true,
    rules: [
      { sid: ME, allow: true },
      { sid: "S-1-5-18", allow: true }
    ],
    reparse: false,
    isDirectory: false
  });
  return {
    v: 1,
    user: ME,
    file: object(),
    dir: { ...object(), isDirectory: true },
    chain: [{ reparse: false }],
    volume: { infoType: "Fixed", infoFs: "NTFS" }
  };
};
const changed = (change: (facts: WindowsFacts) => void) => {
  const facts = good();
  change(facts);
  return decideWindowsFacts(facts);
};

describe("token file decision on injected facts", () => {
  it("T28 accepts only fixed NTFS drives", () => {
    expect(decideWindowsFacts(good())).toEqual([]);
    for (const [infoType, infoFs] of [
      ["Removable", "NTFS"],
      ["Network", "NTFS"],
      ["CDRom", "UDF"],
      ["Ram", "NTFS"],
      ["Unknown", "NTFS"],
      ["NoRootDirectory", ""],
      ["Fixed", "FAT32"],
      ["Fixed", "exFAT"],
      ["Fixed", "ReFS"],
      ["Fixed", ""]
    ] as const) {
      expect(changed((f) => (f.volume = { infoType, infoFs })), `${infoType}/${infoFs}`).toEqual(["ts3"]);
    }
  });

  it("T28 rejects a missing access list even without a foreign entry", () => {
    expect(changed((f) => (f.file.daclPresent = false))).toEqual(["ts7"]);
    expect(changed((f) => (f.dir.daclPresent = false))).toEqual(["ts7"]);
  });

  it("T28 rejects foreign rights, owners, redirects and unusable facts", () => {
    expect(changed((f) => f.file.rules.push({ sid: "S-1-1-0", allow: true }))).toEqual(["ts1"]);
    expect(changed((f) => f.dir.rules.push({ sid: "S-1-3-0", allow: true }))).toEqual(["ts2"]);
    expect(changed((f) => f.file.rules.push({ sid: "S-1-1-0", allow: false }))).toEqual([]);
    expect(changed((f) => (f.file.owner = "S-1-5-19"))).toEqual(["ts5"]);
    expect(changed((f) => (f.dir.owner = "S-1-5-19"))).toEqual(["ts5"]);
    expect(changed((f) => (f.dir.owner = "S-1-5-32-544"))).toEqual([]);
    expect(changed((f) => (f.chain = [{ reparse: false }, { reparse: true }]))).toEqual(["ts6"]);
    expect(changed((f) => (f.file.isDirectory = true))).toEqual(["ts4"]);
    expect(decideWindowsFacts(undefined)).toEqual(["ts4"]);
    const missing = good() as unknown as { file: { owner?: string } };
    delete missing.file.owner;
    expect(decideWindowsFacts(missing)).toEqual(["ts4"]);
  });

  it("T28 accepts only the canonical path form", () => {
    expect(isCanonicalWindowsPath("C:\\a\\token.txt")).toBe(true);
    for (const path of ["\\\\localhost\\C$\\x", "\\\\?\\C:\\x", "a\\b", "C:\\a:alt", "C:\\a\\..\\b", "C:/a/b", "C:\\a.", "C:\\"]) {
      expect(isCanonicalWindowsPath(path), path).toBe(false);
    }
  });

  it("T28 builds the verifier environment itself and refuses a foreign SystemRoot", () => {
    const parent = { SystemRoot: "C:\\Windows", PATH: "C:\\gift", USERPROFILE: "C:\\gift", PSModulePath: "C:\\gift", BLENDER_BRIDGE_TOKEN: TOKEN };
    const env = collectorEnvironment("C:\\a\\t.txt", parent)!;
    expect(Object.values(env).join("|")).not.toContain("gift");
    expect(Object.values(env).join("|")).not.toContain(TOKEN);
    for (const name of ["HOMEDRIVE", "HOMEPATH", "LOGONSERVER", "USERDOMAIN", "USERNAME"]) expect(env[name]).toBe("");
    expect(collectorEnvironment("C:\\a\\t.txt", { SystemRoot: "C:\\gift\\Fremd" })).toBeUndefined();
  });

  it("T28 treats a read failure as refusal", async () => {
    const file = vault.file(vault.folder("lesen"));
    const result = await readProtectedTokenFile(file, {
      readToken: () => {
        throw new Error("EPERM");
      }
    });
    expect(result).toEqual({ ok: false, findings: ["ts8"] });
  }, 20000);
});

describe.runIf(windows)("token file protection with real Windows rights", () => {
  const check = async (path: string) => {
    const result = await readProtectedTokenFile(path);
    return result.ok ? [] : result.findings;
  };

  it("T28 accepts a restricted folder and file and returns the content", async () => {
    const file = vault.file(vault.folder("ok"));
    await expect(readProtectedTokenFile(file)).resolves.toEqual({ ok: true, content: TOKEN });
  }, 20000);

  it("T28 rejects extra rights on the file", async () => {
    const file = vault.file(vault.folder("datei"));
    icacls(file, "/grant", "*S-1-5-32-545:(R)");
    expect(await check(file)).toEqual(["ts1"]);
  }, 20000);

  it("T28 rejects extra rights on the folder only", async () => {
    const folder = vault.folder("ordner");
    const file = vault.file(folder);
    icacls(folder, "/grant", "*S-1-5-32-545:(R)");
    expect(await check(file)).toEqual(["ts2"]);
  }, 20000);

  it("T28 rejects junctions in the parent chain", async () => {
    vault.file(vault.folder("ziel\\unten"));
    const link = join(vault.dir, "umleitung");
    execFileSync(join(process.env.SystemRoot!, "System32", "cmd.exe"), ["/d", "/c", "mklink", "/J", link, join(vault.dir, "ziel")], { stdio: "pipe" });
    expect(await check(join(link, "unten", "token.txt"))).toEqual(["ts6"]);
  }, 20000);

  it("T28 rejects a subst drive", async (context) => {
    vault.file(vault.folder("subst"));
    const letter = ["T", "U", "Q", "O", "N"].find((l) => !existsSync(`${l}:\\`))!;
    const subst = join(process.env.SystemRoot!, "System32", "subst.exe");
    try {
      execFileSync(subst, [`${letter}:`, join(vault.dir, "subst")], { stdio: "pipe" });
    } catch {
      context.skip();
    }
    try {
      expect(await check(`${letter}:\\token.txt`)).toEqual(["ts6"]);
    } finally {
      execFileSync(subst, [`${letter}:`, "/D"], { stdio: "pipe" });
    }
  }, 20000);

  it("T28 refuses with ts4 when the verifier is missing, fails, talks nonsense or hangs", async () => {
    const file = vault.file(vault.folder("pruefer"));
    const fake = (code: string) => ({ file: process.execPath, args: ["-e", code] });
    const commands = [
      { file: "C:\\gibt\\es\\nicht.exe", args: [] },
      fake("process.exitCode=1"),
      fake("process.stdout.write('kein json')"),
      fake(`process.stdout.write(${JSON.stringify(JSON.stringify(good()))});process.exitCode=1`),
      fake("setInterval(()=>{},1000)"),
      fake("process.stdout.write('x'.repeat(200000))")
    ];
    for (const command of commands) {
      const result = await readProtectedTokenFile(file, { command, timeoutMs: 700 });
      expect(result, command.args.join(" ")).toEqual({ ok: false, findings: ["ts4"] });
    }
    const spy = fake("process.stdout.write(JSON.stringify({a:process.argv,e:process.env}));process.exitCode=1");
    const { collectWindowsFacts } = await import("../../src/token-file.js");
    expect(await collectWindowsFacts(file, { command: spy })).toBeUndefined();
    expect(leaks(JSON.stringify(spy) + JSON.stringify(collectorEnvironment(file, process.env)), TOKEN)).toBe(false);
    expect(currentSid()).toMatch(/^S-1-5-21-/);
  }, 30000);
});

describe.runIf(!windows)("token file protection with POSIX modes", () => {
  it("T28 accepts owner-only modes and rejects group access and links", async () => {
    const folder = vault.folder("posix");
    const file = vault.file(folder);
    await expect(readProtectedTokenFile(file)).resolves.toEqual({ ok: true, content: TOKEN });
    chmodSync(file, 0o640);
    await expect(readProtectedTokenFile(file)).resolves.toEqual({ ok: false, findings: ["ts1"] });
    chmodSync(file, 0o600);
    const link = join(folder, "link.txt");
    symlinkSync(file, link);
    // POSIX link modes can also trigger a permission finding on the link itself.
    const result = await readProtectedTokenFile(link);
    expect(result.ok).toBe(false);
    expect(result).toHaveProperty("findings.0", "ts6");
    expect(result).not.toHaveProperty("content");
  });
});
