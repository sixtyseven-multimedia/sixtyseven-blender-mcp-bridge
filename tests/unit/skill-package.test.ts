import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { approvalsSchema, indexSchema, requiresSchema, canonicalJson, packageDigest, type Manifest } from "../../src/skill-package/format.js";
import { assertReleaseSource, planSkillBuild } from "../../src/skill-package/build.js";
import { listingSchema, loadSkillRegistry } from "../../src/skill-package/loader.js";
import { resolveStatuses } from "../../src/skill-package/status.js";
import { parseSkillBlocklist } from "../../src/skill-package/blocklist.js";
import { inventory, restoreServerTree, swapServerTree } from "../../src/skill-package/deployment.js";
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";

const directories: string[] = [];
const tools = new Set(TOOL_DEFINITIONS.map(({ name }) => name).concat("blender_show_preview"));
const commit = "1b67b09c5406969c024ceb3d9b82e52d92487fe9";
const workspace = () => {
  const path = mkdtempSync(join(tmpdir(), "blender-skill-test-"));
  directories.push(path);
  return path;
};
afterEach(() => {
  for (const dir of directories.splice(0)) rmSync(dir, { recursive: true, force: true });
});

const planned = (path = "skills") => planSkillBuild(path, "0.1.0", commit, tools);
function fixture() {
  const root = workspace();
  const build = planned();
  for (const pkg of build.checked) {
    for (const [path, content] of pkg.files) {
      const destination = join(root, pkg.manifest.name, path);
      mkdirSync(dirname(destination), { recursive: true });
      writeFileSync(destination, content);
    }
  }
  writeFileSync(join(root, "index.json"), canonicalJson(build.index));
  return root;
}
const load = (root: string, rules: readonly string[] = []) =>
  loadSkillRegistry(new Set([...tools].filter((tool) => tool !== "blender_show_preview")), "1.3.0", rules, undefined, root);

describe("skill packages", () => {
  it("reproduces V-0 and every approved manifest from its checked-in bytes", () => {
    expect(packageDigest(new Map([["SKILL.md", Buffer.from("x\n")], ["skill.manifest.json", Buffer.from("{}\n")]])))
      .toBe("f7625be44fdd41582b44f673a6dc2d934ce6d8c5ab79e6e35abebdb342a698a8");
    expect(planned().index.packages.map(({ package_sha256 }) => package_sha256)).toEqual([
      "b7c94bb13dd22f6271a14950245aa74fc2c990d092a70f05e660e37307a38ae4",
      "d7c4fcd1463dad74c33c4979f0575472849ae88e7a799871d58e4ffa284848e3",
      "ed6dbe9190c4eb95262126cb664ad51f85d9cc34c057d13ce327107f1f17227d",
      "a8416b4a9ba059d08ecf22f1dd24a3eeb7c12907ebb662b0b119c20bde569175",
      "bf45e60c49827aa6a49d30f0aad5f23c55b32bf568768b56fc77ae729f65e469",
      "9531251df9eed3e706a89034ec67af0dce3da8a947bd451a0cf8dc3aaa873b9f",
      "710b1a490300278b2ae6a426b5c93df39867eee3f5a835e9943946cc2980b380",
      "1402d89056a6848a290094fd600effb7d20c23b815a7e1515ec72c016c6102d1",
      "68f59e2b8069d7a69e9110865370ff7a9233e1658072b326ddf4503f5f10b167",
      "0ffb15041a38bf0b44fbc7324de8625a0b0dd4e97f63776cb1b74b5aa0182072",
      "9b1351872b84c793f4801081394f192f8dfdd415e457c78728dba3cc74564969",
      "6f075a461097ddfe9e68303cd35b0009c236c383bf2556933ef628cdc0b65b65",
      "c5dfc952378faaf04511a5bb14200d402bc681b19a02ef069ad403cb8014a708",
      "24738205b8721430b735d5c569f3ea5d46c9ef34bb61b48d9b865c5c2538489d",
      "4402eae73458c8ebeccbe05874238b901bc0bc83cd2edd24127bc013bbc030ac",
      "a185114119003c2e28a5ba00d2008d1b0b6e612eb190f583c4cdf1623a29e6d3",
      "4c37b7eb0e8582133d5534299ca1b59f120ff2cc3c2747ae0cabeac38d165b0f",
      "052dd483aa992664f5324451ee0703cfc1a91958ae22648f93644285e2c848f1",
      "6522d928127898e47fe863c62790d05e0ec6e39ef12c7f69085a1cb6c19135a3"
    ]);
    expect(canonicalJson(planned().index)).toBe(canonicalJson(planned().index));
  }, 30_000);

  it.each(["missing", "wrong", "duplicate", "incomplete"] as const)("refuses %s approval data", (defect) => {
    const source = join(workspace(), "skills");
    cpSync("skills", source, { recursive: true });
    const target = join(source, "approvals.json");
    const { approvals } = JSON.parse(readFileSync(target, "utf8")) as { approvals: Record<string, string>[] };
    const first = approvals[0]!;
    if (defect === "missing") approvals.shift();
    if (defect === "wrong") first.package_sha256 = "0".repeat(64);
    if (defect === "duplicate") approvals.push({ ...first });
    if (defect === "incomplete") delete first.approved_by;
    writeFileSync(target, canonicalJson({ approvals }));
    expect(() => planned(source)).toThrow();
  });

  it("builds and loads 24 packages and rejects a 25th at each boundary", () => {
    const source = join(workspace(), "skills");
    cpSync("skills", source, {recursive:true});
    const template = planned().checked.find(pkg => pkg.manifest.name === "bridge-basics")!;
    const file = join(source,"approvals.json");
    const { approvals } = approvalsSchema.parse(JSON.parse(readFileSync(file,"utf8")));
    const add = (n: number) => {
      const name = "fixture-" + n;
      const manifest = {...template.manifest, name};
      const files = new Map(template.files);
      files.set("skill.manifest.json",Buffer.from(canonicalJson(manifest)));
      mkdirSync(join(source,name));
      for (const [path, content] of files) writeFileSync(join(source,name,path),content);
      approvals.push({name,version:manifest.version,package_sha256:packageDigest(files),
        approved_by:"fixture",approved_on:"2026-12-13"});
      writeFileSync(file,canonicalJson({approvals}));
    };
    for (let n=1;n<=5;n++) add(n);
    const { index } = planned(source);
    expect(index.packages).toHaveLength(24);
    const root = workspace();
    for (const { name } of index.packages) cpSync(join(source,name),join(root,name),{recursive:true});
    const path = join(root,"index.json");
    writeFileSync(path,canonicalJson(index));
    const { listing } = loadSkillRegistry(tools,"1.5.0",[],undefined,root);
    expect(listing.skills.map(s=>s.status)).toEqual(Array(24).fill("ready"));
    expect(listingSchema.safeParse(listing).success).toBe(true);
    const names = listing.skills.map(s=>s.name);
    expect(requiresSchema.safeParse({...template.manifest.requires,skills:names}).success).toBe(true);
    add(6);
    expect(() => planned(source)).toThrow();
    expect(approvalsSchema.safeParse({approvals}).success).toBe(false);
    const tooMany = {...index,packages:[...index.packages,{...index.packages[0]!,name:"zz-extra"}]};
    expect(indexSchema.safeParse(tooMany).success).toBe(false);
    expect(listingSchema.safeParse({...listing,skills:[...listing.skills,listing.skills[0]]}).success).toBe(false);
    expect(requiresSchema.safeParse({...template.manifest.requires,skills:[...names,"zz-extra"]}).success).toBe(false);
    expect(()=>resolveStatuses([...names,"zz-extra"],new Map(),new Map(),new Set(),tools,"1.5.0")).toThrow();
    writeFileSync(path,canonicalJson(tooMany));
    expect(load(root).listing.catalog_status).toBe("index_invalid");
  },30_000);

  it("requires protocol 1.4 for scripting and keeps the original packages ready on 1.3", () => {
    const root = fixture();
    const registry = load(root);
    expect(registry.listing.skills.filter(s => s.status === "ready")).toHaveLength(14);
    expect(registry.listing.skills.find(s => s.name === "blender-bridge-scripting"))
      .toMatchObject({ status: "unavailable", reason: "protocol_unsupported" });
    expect(registry.listing.skills.find(s => s.name === "modeling-core"))
      .toMatchObject({ status: "unavailable", reason: "protocol_unsupported" });
    expect(registry.files.has("blender-bridge-scripting")).toBe(false);
  });

  it("keeps all sixteen packages ready without preview on 1.4 and never rereads retrieved bytes", () => {
    const root = fixture();
    const registry = loadSkillRegistry(new Set([...tools].filter(tool => tool !== "blender_show_preview")), "1.4.0", [], undefined, root);
    expect(registry.listing.skills.filter(s => s.status === "ready")).toHaveLength(16);
    expect(registry.listing.skills.filter(s => s.reason === "protocol_unsupported").map(s => s.name))
      .toEqual(["animation-mechanics","animation-qa","animation-timing-staging"]);
    const file = registry.files.get("bridge-basics")?.get("SKILL.md");
    expect(file).toBeDefined();
    writeFileSync(join(root, "bridge-basics", "SKILL.md"), "changed");
    expect(registry.files.get("bridge-basics")?.get("SKILL.md")).toEqual(file);
    expect(load(root).listing.skills.find(({ name }) => name === "bridge-basics")).toMatchObject({ status: "unavailable", reason: "digest_mismatch" });
    expect(load(root, ["bridge-basics@0.2.0-draft"]).listing.skills.find(({ name }) => name === "bridge-basics")).toMatchObject({ status: "blocked" });
  });

  it.each(["missing", "invalid", "duplicate", "oversize"] as const)("reports a globally invalid %s index", (defect) => {
    const root = fixture();
    const path = join(root, "index.json");
    if (defect === "missing") rmSync(path);
    else if (defect === "invalid") writeFileSync(path, "not json\n");
    else if (defect === "oversize") writeFileSync(path, "x".repeat(256 * 1024 + 1));
    else writeFileSync(path, readFileSync(path, "utf8").replace('"release": "0.1.0",', '"release": "old", "release": "0.1.0",'));
    expect(load(root).listing).toEqual({ catalog_status: "index_invalid", reason: "index_invalid", skills: [] });
  });

  it("refuses a linked root and isolates a linked intermediate component", () => {
    const root = fixture();
    const base = workspace();
    const type = process.platform === "win32" ? "junction" : "dir";
    symlinkSync(root, join(base, "linked"), type);
    expect(load(join(base, "linked")).listing.catalog_status).toBe("index_invalid");
    const referenceDir = join(root, "precision-and-spatial-planning");
    cpSync(referenceDir, join(base, "external"), { recursive: true });
    rmSync(referenceDir, { recursive: true });
    symlinkSync(join(base, "external"), referenceDir, type);
    const catalog = load(root).listing;
    expect(catalog.skills).toEqual(expect.arrayContaining([
      expect.objectContaining({ name: "bridge-basics", status: "ready" }),
      expect.objectContaining({ name: "precision-and-spatial-planning", status: "unavailable", reason: "link_not_allowed" })
    ]));
  });

  it("locates every member of intertwined cycles and applies explicit block first", () => {
    const manifest = (skills: string[]): Pick<Manifest, "requires"> => ({ requires: { skills, tools: [], optional_tools: [], min_bridge_protocol: "1.1.0" } });
    const graph = new Map([["aaa", manifest(["bbb", "ccc"])], ["bbb", manifest(["aaa"])], ["ccc", manifest(["bbb"])],
      ["self", manifest(["self"])], ["later", manifest(["ccc", "bbb"])]]);
    const statuses = resolveStatuses([...graph.keys()], graph, new Map([["self", "integrity"]]), new Set(["self"]), new Set(), "1.1.0");
    for (const key of ["aaa", "bbb", "ccc"]) expect(statuses.get(key)).toEqual({ status: "unavailable", reason: "cycle" });
    expect(statuses.get("self")).toEqual({ status: "blocked", reason: "blocklist" });
    expect(statuses.get("later")).toEqual({ status: "unavailable", reason: "dependency:bbb" });
  });

  it.each([
    [" ", "empty_entry"], ["ok-skill,", "empty_entry"], ["bad@!", "syntax"], ["same,same", "duplicate"],
    [Array.from({ length: 65 }, (_, i) => "skill" + i).join(","), "too_many"],
    ["x".repeat(121), "too_long"], [" ".repeat(4097), "too_long"]
  ])("rejects invalid blocklist data with %s", (source, reason) => {
    expect(() => parseSkillBlocklist(source)).toThrow(expect.objectContaining({ reason: "skills_blocklist_" + reason }));
  });

  it("recognizes all revocation match forms and allows unknown entries", () => {
    expect(parseSkillBlocklist("")).toEqual([]);
    const digest = planned().index.packages.find(({ name }) => name === "bridge-basics")!.package_sha256;
    expect(parseSkillBlocklist(" unknown , bridge-basics@0.2.0-draft, sha256:" + digest)).toHaveLength(3);
    const root = fixture();
    for (const rule of ["bridge-basics", "bridge-basics@0.2.0-draft", "sha256:" + digest]) {
      expect(load(root, [rule]).listing.skills.find(({ name }) => name === "bridge-basics")?.status).toBe("blocked");
    }
  });

  it("refuses a dirty checkout or mismatched release commit", () => {
    const cwd = workspace();
    const git = (...args: string[]) => execFileSync("git", args, { cwd, encoding: "utf8" }).trim();
    git("init", "--quiet");
    writeFileSync(join(cwd, "format.json"), "{}\n");
    git("add", "format.json");
    git("-c", "user.name=Skill Test", "-c", "user.email=skill@example.invalid", "commit", "--quiet", "-m", "fixture");
    const head = git("rev-parse", "HEAD");
    expect(assertReleaseSource(cwd, head)).toBe(git("rev-parse", "HEAD^{tree}"));
    expect(() => assertReleaseSource(cwd, "0".repeat(40))).toThrow("differs from HEAD");
    writeFileSync(join(cwd, "format.json"), "{} ");
    expect(() => assertReleaseSource(cwd, head)).toThrow("checkout must be clean");
  });

  it("restores the original server tree including absence of newly introduced data", () => {
    const root = workspace();
    const current = join(root, "dist");
    const staged = join(root, "staged");
    const rollback = join(root, "rollback");
    mkdirSync(current);
    writeFileSync(join(current, "stdio.js"), "old");
    mkdirSync(join(staged, "skills"), { recursive: true });
    writeFileSync(join(staged, "stdio.js"), "new");
    writeFileSync(join(staged, "skills", "index.json"), "new");
    const before = inventory(current);
    expect(swapServerTree(current, staged, rollback)).toContainEqual(
      expect.objectContaining({ path: "skills/index.json", previouslyPresent: false }));
    restoreServerTree(current, rollback, join(root, "retired"));
    expect(inventory(current)).toEqual(before);
    expect(existsSync(join(current, "skills"))).toBe(false);
  });
});
