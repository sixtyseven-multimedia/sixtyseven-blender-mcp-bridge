import { lstatSync, readFileSync, readdirSync, renameSync, realpathSync } from "node:fs";
import { basename, dirname, join, relative, resolve } from "node:path";
import { hash } from "./format.js";

export function inventory(root: string) {
  function walk(directory: string): { path: string; sha256: string }[] {
    return readdirSync(directory).sort().flatMap((name) => {
      const file = join(directory, name);
      const stat = lstatSync(file);
      if (stat.isSymbolicLink()) throw new Error("link in deployment inventory");
      if (stat.isDirectory()) return walk(file);
      if (!stat.isFile()) throw new Error("nonregular deployment file");
      return [{ path: relative(root, file).split("\\").join("/"), sha256: hash(readFileSync(file)) }];
    });
  }
  if (!lstatSync(root).isDirectory()) throw new Error("bad deployment root");
  return walk(root);
}

export function swapServerTree(current: string, staged: string, rollback: string) {
  const parent = dirname(resolve(current));
  if (basename(current) !== "dist" || [staged, rollback].some((path) => dirname(resolve(path)) !== parent) ||
      new Set([current, staged, rollback].map((path) => resolve(path).toLowerCase())).size !== 3 ||
      realpathSync.native(parent) !== realpathSync.native(dirname(resolve(staged)))) {
    throw new Error("expected distinct sibling server directories");
  }
  const before = inventory(current);
  const after = inventory(staged);
  const existing = new Set(before.map(({ path }) => path));
  renameSync(current, rollback);
  try {
    renameSync(staged, current);
  } catch (error) {
    renameSync(rollback, current);
    throw error;
  }
  return after.map((file) => ({ ...file, previouslyPresent: existing.has(file.path) }));
}

export function restoreServerTree(current: string, rollback: string, retired: string) {
  return swapServerTree(current, rollback, retired);
}
