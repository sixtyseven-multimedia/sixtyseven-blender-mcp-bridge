import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { basename, dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { approvalsSchema, canonicalJson, hash, indexSchema, KiB, MAX_PACKAGES, parseCanonical, sourceSchema, validName } from "./format.js";
import { PackageTree, readPackage } from "./package-tree.js";
import { animationTools } from "../tools/animation.js";
import { exportTools } from "../tools/export.js";
import { documentTools } from "../tools/documents.js";
import { sceneControlsTool } from "../tools/scene-controls.js";
import { appendTools } from "../tools/append.js";
import { cycleMembers } from "./status.js";

export function planSkillBuild(source: string, release: string, commit: string, tools: ReadonlySet<string>) {
  sourceSchema.parse({ release, commit });
  const tree = new PackageTree(source);
  const approvals = parseCanonical(tree.read("approvals.json", 64 * KiB), approvalsSchema).approvals;
  const names = tree.names("", MAX_PACKAGES + 2).filter((name) => name !== "approvals.json" && name !== "NOTICE");
  if (names.length > MAX_PACKAGES || names.some((name) => !validName(name))) throw new Error("invalid skill directories");
  const checked = names.map((name) => readPackage(tree, name));
  const graph = new Map(checked.map(({ manifest }) => [manifest.name, manifest.requires.skills]));
  if (cycleMembers(graph).size) throw new Error("cyclic skill dependency");
  const packages = checked.map((pkg) => {
    const { name, version, requires } = pkg.manifest;
    if (requires.skills.some((entry) => !graph.has(entry))) throw new Error("missing skill dependency: " + name);
    if ([...requires.tools, ...requires.optional_tools].some((entry) => !tools.has(entry))) throw new Error("unknown tool: " + name);
    const approval = approvals.find((entry) => entry.name === name && entry.version === version && entry.package_sha256 === pkg.digest);
    if (!approval) throw new Error("approval mismatch: " + name);
    return { name, version, package_sha256: pkg.digest, bytes: pkg.bytes, files: pkg.files.size,
      approved: { by: approval.approved_by, on: approval.approved_on } };
  });
  if (approvals.length !== packages.length) throw new Error("approval inventory mismatch");
  return { checked, index: indexSchema.parse({ format: "bridge-skill-index/1", release, commit, packages }) };
}

function git(cwd: string, ...args: string[]) {
  return execFileSync("git", args, { cwd, encoding: "utf8" }).trim();
}

export function assertReleaseSource(cwd: string, commit: string): string {
  if (git(cwd, "rev-parse", "HEAD") !== commit) throw new Error("release commit differs from HEAD");
  if (git(cwd, "status", "--porcelain", "--untracked-files=all")) throw new Error("release checkout must be clean");
  return git(cwd, "rev-parse", "HEAD^{tree}");
}

function writeBuild(target: string, plan: ReturnType<typeof planSkillBuild>) {
  const parent = dirname(target);
  const scratch = join(dirname(parent), ".tmp");
  mkdirSync(scratch, { recursive: true });
  const temporary = mkdtempSync(join(scratch, "skill-stage-"));
  for (const pkg of plan.checked) {
    for (const [path, content] of pkg.files) {
      const destination = join(temporary, pkg.manifest.name, path);
      mkdirSync(dirname(destination), { recursive: true });
      writeFileSync(destination, content, { flag: "wx" });
    }
  }
  writeFileSync(join(temporary, "index.json"), canonicalJson(plan.index), { flag: "wx" });
  const previous = join(scratch, basename(temporary) + "-previous");
  if (existsSync(target)) renameSync(target, previous);
  try {
    renameSync(temporary, target);
  } catch (error) {
    if (existsSync(previous)) renameSync(previous, target);
    throw error;
  }

}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const cwd = fileURLToPath(new URL("../../", import.meta.url));
  const args = process.argv.slice(2);
  if (args.length && (args.length !== 3 || args[0] !== "--release")) throw new Error("usage: --release VERSION COMMIT");
  const pkg = JSON.parse(readFileSync(join(cwd, "package.json"), "utf8")) as { version: string };
  const release = args[1] ?? pkg.version;
  const commit = args[2] ?? git(cwd, "rev-parse", "HEAD");
  const tree = args.length ? assertReleaseSource(cwd, commit) : undefined;
  const reference = JSON.parse(readFileSync(join(cwd, "tests/reference/stdio-publication.json"), "utf8")) as {
    tools: { name: string }[];
  };
  const tools = new Set([...reference.tools.map(({ name }) => name), ...animationTools.map(({ name }) => name), ...exportTools.map(({ name }) => name), ...documentTools.map(({ name }) => name), sceneControlsTool.name, ...appendTools.map(({ name }) => name), "blender_show_preview"]);
  const plan = planSkillBuild(join(cwd, "skills"), release, commit, tools);
  const target = join(cwd, "dist/skills");
  if (relative(cwd, target) !== join("dist", "skills")) throw new Error("invalid skill output path");
  writeBuild(target, plan);
  // eslint-disable-next-line no-restricted-properties -- stdout here belongs to the standalone build CLI.
  if (tree) process.stdout.write(JSON.stringify({ commit, tree, index_sha256: hash(canonicalJson(plan.index)) }) + "\n");
}
