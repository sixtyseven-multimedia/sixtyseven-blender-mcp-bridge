import assert from "node:assert/strict";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { planSkillBuild } from "../dist/skill-package/build.js";
import { validPath, canonicalJson } from "../dist/skill-package/format.js";
import { loadSkillRegistry } from "../dist/skill-package/loader.js";
import { resolveStatuses } from "../dist/skill-package/status.js";
import { TOOL_DEFINITIONS } from "../dist/tools/register-tools.js";

const tools = new Set(TOOL_DEFINITIONS.map(({ name }) => name).concat("blender_show_preview"));
const commit = "1b67b09c5406969c024ceb3d9b82e52d92487fe9";
mkdirSync(".tmp", { recursive: true });
const scratch = mkdtempSync(join(".tmp", "skill-mutants-"));
const changedIndex = join(scratch, "changed-index");
cpSync("dist/skills", changedIndex, { recursive: true });
const parse = (path) => JSON.parse(readFileSync(path, "utf8"));
const indexPath = join(changedIndex, "index.json");
const index = parse(indexPath);
index.packages.find(({ name }) => name === "bridge-basics").package_sha256 = "0".repeat(64);
writeFileSync(indexPath, canonicalJson(index));
const packageCount = planSkillBuild("skills", "0.1.0", commit, tools).index.packages.length;
const changedSource = join(scratch, "changed-source");
cpSync("skills", changedSource, { recursive: true });
const approvalPath = join(changedSource, "approvals.json");
const approvals = parse(approvalPath);
approvals.approvals.find(({ name }) => name === "bridge-basics").package_sha256 = "0".repeat(64);
writeFileSync(approvalPath, canonicalJson(approvals));
const graph = new Map([["self", { requires: { skills: ["self"], tools: [], min_bridge_protocol: "1.1.0" } }]]);
const statusOf = (fn) => fn(["self"], graph, new Map(), new Set(["self"]), tools, "1.1.0").get("self").status;

const cases = [
  ["hash", "loader", "pkg.digest !== package_sha256", "false",
    () => loadSkillRegistry(tools, "1.1.0", [], undefined, changedIndex).listing.skills.find(({ name }) => name === "bridge-basics").reason,
    (m) => m.loadSkillRegistry(tools, "1.1.0", [], undefined, changedIndex).listing.skills.find(({ name }) => name === "bridge-basics").status,
    "digest_mismatch", "ready"],
  ["allowlist", "format", 'return match !== null && !WINDOWS_RESERVED.test(match[1]);', 'return true;',
    () => validPath("skill.manifest.json"), (m) => m.validPath("skill.manifest.json"), false, true],
  ["blocklist", "loader", "rules.has(name) ||", "false ||",
    () => loadSkillRegistry(tools, "1.1.0", ["bridge-basics"]).listing.skills.find(({ name }) => name === "bridge-basics").status,
    (m) => m.loadSkillRegistry(tools, "1.1.0", ["bridge-basics"], undefined, "dist/skills").listing.skills.find(({ name }) => name === "bridge-basics").status,
    "blocked", "ready"],
  ["status priority", "status", "if (blocked.has(name))", "if (blocked.has(name) && !cycles.has(name))",
    () => statusOf(resolveStatuses), (m) => statusOf(m.resolveStatuses), "blocked", "unavailable"],
  ["approval", "build", "entry.package_sha256 === pkg.digest", "true",
    () => {
      try { return planSkillBuild(changedSource, "0.1.0", commit, tools).index.packages.length; }
      catch (error) { return error.message; }
    },
    (m) => m.planSkillBuild(changedSource, "0.1.0", commit, tools).index.packages.length,
    "approval mismatch: bridge-basics", packageCount]
];
for (const [label, module, original, replacement, baseline, modified, expected, bad] of cases) {
  assert.equal(baseline(), expected, "baseline " + label);
  const target = mkdtempSync(join(scratch, "case-"));
  for (const dir of ["skill-package", "bridge", "tools", "sdk"]) {
    cpSync(join("dist", dir), join(target, dir), { recursive: true });
  }
  for (const file of readdirSync("dist").filter((name) => name.endsWith(".js"))) {
    cpSync(join("dist", file), join(target, file));
  }
  const file = join(target, "skill-package", module + ".js");
  const source = readFileSync(file, "utf8");
  assert.equal(source.split(original).length, 2, "unique mutation anchor " + label);
  writeFileSync(file, source.replace(original, replacement));
  assert.equal(modified(await import(pathToFileURL(file).href)), bad, "mutation outcome " + label);
  process.stdout.write("PASS caught " + label + " mutation\n");
}
