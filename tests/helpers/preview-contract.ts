import { isDeepStrictEqual } from "node:util";

export function assertPreviewCatalog(actual: { name: string }[], expected: { name: string }[]): void {
  const names = actual.map((t) => t.name);
  if (new Set(names).size !== names.length) throw new Error("duplicate tool");
  const byName = new Map(actual.map((t) => [t.name, t]));
  for (const tool of expected) {
    if (!byName.has(tool.name)) throw new Error("missing tool");
    if (!isDeepStrictEqual(byName.get(tool.name), tool)) throw new Error("changed tool");
  }
  if (actual.some((t) => !expected.some((e) => e.name === t.name))) throw new Error("additional tool");
}

export function assertNoPreviewLeak(reply: Record<string, unknown>, stderr: string, marker: string): void {
  const visible = Object.fromEntries(Object.entries(reply).filter(([key]) => key !== "_meta"));
  if (JSON.stringify(visible).includes(marker) || stderr.includes(marker)) throw new Error("preview leak");
}
