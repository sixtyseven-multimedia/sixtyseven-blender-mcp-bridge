import { ConfigError, type ConfigReason } from "../errors.js";
import { HASH, VERSION, validName } from "./format.js";

export function parseSkillBlocklist(raw: string | undefined): readonly string[] {
  const fail = (reason: ConfigReason): never => {
    throw new ConfigError("Invalid skill blocklist.", reason, "BLENDER_SKILLS_BLOCKLIST");
  };
  if (raw === undefined || raw === "") return [];
  if (Buffer.byteLength(raw) > 4096) fail("skills_blocklist_too_long");
  const entries = raw.split(",").map((entry) => entry.replace(/^[ \t]+|[ \t]+$/g, ""));
  if (entries.length > 64) fail("skills_blocklist_too_many");
  const seen = new Set<string>();
  for (const entry of entries) {
    if (!entry) fail("skills_blocklist_empty_entry");
    if (entry.length > 120) fail("skills_blocklist_too_long");
    const [name, version, ...rest] = entry.split("@");
    const valid = entry.startsWith("sha256:") ? HASH.test(entry.slice(7)) :
      validName(name ?? "") && rest.length === 0 && (version === undefined || VERSION.test(version));
    if (!valid) fail("skills_blocklist_syntax");
    if (seen.has(entry)) fail("skills_blocklist_duplicate");
    seen.add(entry);
  }
  return entries;
}
