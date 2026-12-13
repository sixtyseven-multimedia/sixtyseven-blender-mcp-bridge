import { MAX_PACKAGES, type Manifest } from "./format.js";

export type SkillStatus = { status: "ready" | "unavailable" | "blocked"; reason?: string };
export function cycleMembers(graph: ReadonlyMap<string, readonly string[]>): Set<string> {
  const cyclic = new Set<string>();
  if (graph.size > MAX_PACKAGES) throw new RangeError("skill graph exceeds package limit");
  // Mutual reachability gives the full component.
  for (const [name, edges] of graph) {
    const seen = new Set<string>();
    const pending = [...edges];
    while (pending.length) {
      const current = pending.pop()!;
      if (current === name) { cyclic.add(name); break; }
      if (!seen.has(current)) {
        seen.add(current);
        pending.push(...(graph.get(current) ?? []));
      }
    }
  }
  return cyclic;
}

const compareVersion = (actual: string, required: string) => {
  const a = actual.split(".").map(Number);
  const b = required.split(".").map(Number);
  for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i]! - b[i]!;
  return 0;
};

export function resolveStatuses(
  names: readonly string[], manifests: ReadonlyMap<string, Pick<Manifest, "requires">>,
  unavailable: ReadonlyMap<string, string>, blocked: ReadonlySet<string>,
  tools: ReadonlySet<string>, protocol: string
): Map<string, SkillStatus> {
  if (names.length > MAX_PACKAGES) throw new RangeError("skill inventory exceeds package limit");
  const graph = new Map([...manifests].map(([name, manifest]) => [name, manifest.requires.skills]));
  const cycles = cycleMembers(graph);
  const statuses = new Map<string, SkillStatus>();
  for (const name of names) {
    const manifest = manifests.get(name);
    const missing = manifest?.requires.tools.filter((tool) => !tools.has(tool)).sort() ?? [];
    const reason = unavailable.get(name) ?? (missing.length ? "requires_tool_missing:" + missing.join(",") :
      manifest && compareVersion(protocol, manifest.requires.min_bridge_protocol) < 0 ? "protocol_unsupported" : undefined);
    if (blocked.has(name)) statuses.set(name, { status: "blocked", reason: "blocklist" });
    else if (reason) statuses.set(name, { status: "unavailable", reason });
    else if (cycles.has(name)) statuses.set(name, { status: "unavailable", reason: "cycle" });
  }
  const known = new Set(names);
  function visit(name: string): SkillStatus {
    const existing = statuses.get(name);
    if (existing) return existing;
    const dependency = [...(graph.get(name) ?? [])].sort().find((skill) => !known.has(skill) || visit(skill).status !== "ready");
    const result: SkillStatus = dependency
      ? { status: "unavailable", reason: (known.has(dependency) ? "dependency:" : "dependency_missing:") + dependency }
      : { status: "ready" };
    statuses.set(name, result);
    return result;
  }
  for (const name of names) visit(name);
  return statuses;
}
