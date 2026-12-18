// One product version everywhere (audit R01). The protocol version is a separate axis and is not compared here.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const read = (path: string): string => readFileSync(new URL(`../../${path}`, import.meta.url), "utf8");
const pkg = JSON.parse(read("package.json")) as { version: string; private?: boolean; repository: { url: string };
  bugs: { url: string }; homepage: string };

describe("release identity", () => {
  it("uses a plain semantic product version", () => {
    expect(pkg.version).toMatch(/^\d+\.\d+\.\d+$/);
  });

  it("matches the lockfile, the Python bridge and the add-on metadata", () => {
    const lock = JSON.parse(read("package-lock.json")) as { version: string; packages: Record<string, { version?: string }> };
    expect(lock.version).toBe(pkg.version);
    expect(lock.packages[""]?.version).toBe(pkg.version);
    expect(/BRIDGE_VERSION = "([^"]+)"/.exec(read("blender_addon/blender_chatgpt_bridge/protocol.py"))?.[1]).toBe(pkg.version);
    const info = /"version": \((\d+), (\d+), (\d+)\)/.exec(read("blender_addon/blender_chatgpt_bridge/__init__.py"));
    expect(info?.slice(1, 4).join(".")).toBe(pkg.version);
  });

  it("points issues and homepage at this project, not at the upstream project", () => {
    for (const url of [pkg.repository.url, pkg.bugs.url, pkg.homepage]) {
      expect(url).toContain("sixtyseven-multimedia/sixtyseven-blender-mcp-bridge");
      expect(url).not.toContain("bakaroart");
    }
  });

  it("cannot be published to a package registry by accident", () => {
    expect(pkg.private).toBe(true);
  });
});
