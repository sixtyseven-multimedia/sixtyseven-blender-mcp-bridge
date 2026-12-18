// Loads the frozen reference data under contract/. Read-only by design.
import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
export const CONTRACT = join(ROOT, "contract");

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
export type Args = { [key: string]: Json };
export type Spec = "required" | "optional" | { default: Json };

export interface Variants {
  tag: string | null;
  variants: Record<string, Record<string, Spec>>;
}
export interface Inventory {
  projectedTools: string[];
  noArgumentTools: string[];
  /** Tools that are deliberately published without an output schema (image tools, d5aee46). */
  outputSchemaExempt?: string[];
  tools: Record<string, Variants>;
  nested: Record<string, Record<string, Variants>>;
}
export interface Vector {
  id: string;
  tool: string;
  expect: "accept" | "reject";
  kind: "positive" | "boundary" | "field" | "rule";
  variant?: string;
  rule?: string;
  base?: string;
  changed?: string[];
  args: Args;
  wire?: Args;
}
export interface Limit {
  id: string;
  tool: string;
  path: string;
  kind: string;
  bound: number;
  accept?: string;
  reject?: string;
  note?: string;
}
export interface Rule {
  id: string;
  publishable: boolean;
  tool: string;
  source: string;
  text: string;
}
export interface Gap {
  vector: string;
  rule: string;
  c1Projection?: string;
}
export interface PublishedTool {
  name: string;
  description?: string;
  inputSchema: Record<string, unknown>;
  outputSchema?: Record<string, unknown>;
  [key: string]: unknown;
}
export interface Golden {
  tools: PublishedTool[];
  runtimeSchemas: Record<string, unknown>;
}
export interface Manifest {
  files: Record<string, string>;
  vectorCounts: Record<string, number>;
}

const range = (n: number): number[] => Array.from({ length: n }, (_, i) => i);

const triples = (n: number): number[][] => {
  const out: number[][] = [];
  for (let c = 2; out.length < n; c += 1)
    for (let b = 1; b < c && out.length < n; b += 1)
      for (let a = 0; a < b && out.length < n; a += 1) out.push([a, b, c]);
  return out;
};

const pairs = (n: number): number[][] => {
  const out: number[][] = [];
  for (let b = 1; out.length < n; b += 1) for (let a = 0; a < b && out.length < n; a += 1) out.push([a, b]);
  return out;
};

/** Compact directives for large inputs. The Python test implements the same; both check contract/expander-selftest.json. */
export const expand = (value: Json): Json => {
  if (Array.isArray(value)) return value.map(expand);
  if (value === null || typeof value !== "object") return value;
  const keys = Object.keys(value);
  const key = keys.length === 1 ? keys[0]! : "";
  if (!key.startsWith("$")) return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, expand(v)]));
  const arg = value[key]!;
  const n = arg as number;
  switch (key) {
    case "$chars": {
      const [text, count] = arg as [string, number];
      return text.repeat(count);
    }
    case "$cat":
      return (arg as Json[]).map((part) => expand(part) as string).join("");
    case "$repeat": {
      const [item, count] = arg as [Json, number];
      return range(count).map(() => expand(item));
    }
    case "$range":
      return range(n);
    case "$names":
      return range(n).map((i) => `n${i}`);
    case "$pairs":
      return pairs(n);
    case "$triples":
      return triples(n);
    case "$faces": {
      const [count, size] = arg as [number, number];
      return range(count).map((i) => range(size).map((k) => i + k));
    }
    case "$points":
      return range(n).map((i) => ({ co: [i, 0, 0] }));
    case "$line3":
      return range(n).map((i) => [i, 0, 0]);
    case "$line2":
      return range(n).map((i) => [i, 0]);
    default:
      throw new Error(`Unknown directive ${key}`);
  }
};

const read = <T>(file: string): T => JSON.parse(readFileSync(join(CONTRACT, file), "utf8")) as T;

export const loadVectors = (): Vector[] =>
  readdirSync(join(CONTRACT, "vectors"))
    .filter((f) => f.endsWith(".json"))
    .sort()
    .flatMap((f) => {
      const file = read<{ tool: string; vectors: Vector[] }>(join("vectors", f));
      return file.vectors.map((v) => ({
        ...v,
        tool: file.tool,
        args: expand(v.args) as Args,
        ...(v.wire ? { wire: expand(v.wire) as Args } : {})
      }));
    });

export const loadInventory = (): Inventory => read<Inventory>("inventory.json");
export const loadLimits = (): Limit[] => read<{ limits: Limit[] }>("limits.json").limits;
export const loadRules = (): Rule[] => read<{ rules: Rule[] }>("rules.json").rules;
export const loadGaps = (): Gap[] => read<{ gaps: Gap[] }>("gap-register.json").gaps;
export const loadGolden = (): Golden => read<Golden>(join("golden", "publication.json"));
export const loadManifest = (): Manifest => read<Manifest>("manifest.json");
export const loadReferencePublication = (): Record<string, Record<string, unknown>> =>
  read<Record<string, Record<string, unknown>>>("reference-publication.json");
export const loadSelftest = (): { input: Json; expected: Json }[] =>
  read<{ cases: { input: Json; expected: Json }[] }>("expander-selftest.json").cases;

const walk = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(dir, e.name)) : [join(dir, e.name)]));

/** Hashes of every reference file except the manifest itself, with line endings normalised to LF. */
export const hashReferenceFiles = (): Record<string, string> =>
  Object.fromEntries(
    walk(CONTRACT)
      .map((path) => [relative(CONTRACT, path).replaceAll("\\", "/"), path] as const)
      .filter(([name]) => name.endsWith(".json") && name !== "manifest.json")
      .sort(([a], [b]) => (a < b ? -1 : 1))
      .map(([name, path]) => [name, createHash("sha256").update(readFileSync(path, "utf8").replaceAll("\r\n", "\n")).digest("hex")])
  );
