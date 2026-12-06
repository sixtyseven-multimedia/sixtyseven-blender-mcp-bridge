import { execFileSync } from "node:child_process";
import { cpSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const cwd = fileURLToPath(new URL("../", import.meta.url));
const [release, commit, ...extra] = process.argv.slice(2);
if (extra.length || !/^[0-9A-Za-z][0-9A-Za-z._+-]{0,31}$/.test(release ?? "") || !/^[a-f0-9]{40}$/.test(commit ?? "")) {
  throw new Error("usage: npm run package:skill-server -- VERSION COMMIT");
}
const git = (...args) => execFileSync("git", args, { cwd, encoding: "utf8" }).trim();
if (git("rev-parse", "HEAD") !== commit || git("status", "--porcelain", "--untracked-files=all")) {
  throw new Error("release requires the exact clean checkout");
}
const npm = process.env.npm_execpath;
if (!npm) throw new Error("start this step through npm run package:skill-server");
const read = (file) => readFileSync(join(cwd, file));
mkdirSync(join(cwd, ".tmp"), { recursive: true });
const out = mkdtempSync(join(cwd, ".tmp", "skill-release-"));
const output = join(cwd, "dist");
const previous = join(out, "previous-dist");
if (existsSync(output)) renameSync(output, previous);
try {
  execFileSync(process.execPath, [npm, "run", "build"], { cwd, stdio: "inherit" });
} catch (error) {
  if (existsSync(output)) renameSync(output, join(out, "failed-dist"));
  if (existsSync(previous)) renameSync(previous, output);
  throw error;
}
const { assertReleaseSource } = await import("../dist/skill-package/build.js");
const { inventory } = await import("../dist/skill-package/deployment.js");
const tree = assertReleaseSource(cwd, commit);
const artifact = join(out, "artifact");
const dist = join(artifact, "dist");
mkdirSync(dist, { recursive: true });
const rootFiles = new Set([
  "config.js", "entry-config.js", "errors.js", "logger.js", "mcp-server.js", "package-info.js",
  "stdio-server.js", "stdio.js", "stdout-stream.js", "token-file.js"
]);
const nested = new Set(["bridge", "sdk", "skill-package", "skills", "tools", "ui"]);
execFileSync(process.execPath, ["dist/skill-package/build.js", "--release", release, commit], { cwd, stdio: "inherit" });
for (const name of readdirSync(join(cwd, "dist")).sort()) {
  if (!rootFiles.has(name) && !nested.has(name)) continue;
  const source = join(cwd, "dist", name);
  if (lstatSync(source).isSymbolicLink()) throw new Error("link in server artifact");
  cpSync(source, join(dist, name), { recursive: true, dereference: false, errorOnExist: true, force: false });
}
for (const name of ["package.json", "package-lock.json", "LICENSE"]) writeFileSync(join(artifact, name), read(name));
const manifest = { format: "bridge-server-inventory/1", release, commit, tree, files: inventory(dist) };
writeFileSync(join(artifact, "inventory.json"), JSON.stringify(manifest, null, 2) + "\n");
assertReleaseSource(cwd, commit);
process.stdout.write(artifact + "\n");
