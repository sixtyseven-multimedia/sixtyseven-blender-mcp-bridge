// C11: classifies a difference between two published input schemas. Used when a golden update is reviewed.
export type ChangeClass = "breaking" | "review" | "compatible";
export interface Change {
  path: string;
  change: string;
  class: ChangeClass;
}
type Schema = Record<string, unknown>;
const obj = (v: unknown): Schema => (typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Schema) : {});
const list = (v: unknown): string[] => (Array.isArray(v) ? v.map((x) => JSON.stringify(x)) : []);
const LOWER = ["minimum", "minLength", "minItems"];
const UPPER = ["maximum", "maxLength", "maxItems"];
const HANDLED = new Set(["properties", "required", "enum", "type", "additionalProperties", "default", "description", "items", "$schema", ...LOWER, ...UPPER]);

export const classifyDiff = (before: unknown, after: unknown, path = ""): Change[] => {
  const a = obj(before);
  const b = obj(after);
  const out: Change[] = [];
  const add = (change: string, cls: ChangeClass, at = path) => out.push({ path: at, change, class: cls });
  if (JSON.stringify(a.type) !== JSON.stringify(b.type)) add("type changed", "breaking");
  const pa = obj(a.properties);
  const pb = obj(b.properties);
  const wasRequired = new Set(list(a.required));
  const isRequired = new Set(list(b.required));
  for (const key of Object.keys(pa)) {
    if (!(key in pb)) add("property removed", "breaking", `${path}.${key}`);
    else out.push(...classifyDiff(pa[key], pb[key], `${path}.${key}`));
  }
  for (const key of Object.keys(pb))
    if (!(key in pa)) add("property added", isRequired.has(JSON.stringify(key)) ? "breaking" : "compatible", `${path}.${key}`);
  for (const r of isRequired) if (!wasRequired.has(r) && JSON.parse(r) as string in pa) add(`became required ${r}`, "breaking");
  for (const r of wasRequired) if (!isRequired.has(r)) add(`no longer required ${r}`, "review");
  const ea = list(a.enum);
  const eb = list(b.enum);
  for (const v of ea) if (!eb.includes(v)) add(`enum value removed ${v}`, "breaking");
  for (const v of eb) if (!ea.includes(v)) add(`enum value added ${v}`, a.enum === undefined ? "breaking" : "review");
  if (a.additionalProperties !== b.additionalProperties) add("openness changed", b.additionalProperties === false ? "breaking" : "review");
  for (const key of [...LOWER, ...UPPER]) {
    const x = a[key] as number | undefined;
    const y = b[key] as number | undefined;
    if (x === y) continue;
    const tighter = x === undefined || (y !== undefined && (LOWER.includes(key) ? y > x : y < x));
    add(`${key} ${tighter ? "tightened" : "widened"}`, tighter ? "breaking" : "review");
  }
  if (JSON.stringify(a.default) !== JSON.stringify(b.default)) add("default changed", "review");
  if (a.description !== b.description) add("description changed", "review");
  if (a.items !== undefined || b.items !== undefined) out.push(...classifyDiff(a.items, b.items, `${path}[]`));
  // Anything this classifier does not model is never silently compatible.
  for (const key of new Set([...Object.keys(a), ...Object.keys(b)]))
    if (!HANDLED.has(key) && JSON.stringify(a[key]) !== JSON.stringify(b[key])) add(`unmodelled keyword ${key}`, "breaking");
  return out;
};
