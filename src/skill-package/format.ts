import { createHash } from "node:crypto";
import { z } from "zod";

export const MAX_PACKAGES = 24;
export const KiB = 1024;
export const MANIFEST = "skill.manifest.json";
export const NAME = /^[a-z][a-z0-9-]{2,63}$/;
export const VERSION = /^[0-9A-Za-z][0-9A-Za-z._+-]{0,31}$/;
export const HASH = /^[a-f0-9]{64}$/;
export const PROTOCOL = /^\d{1,8}\.\d{1,8}\.\d{1,8}$/;
const WINDOWS_RESERVED = /^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])$/i;
export const validName = (name: string) => NAME.test(name) && !WINDOWS_RESERVED.test(name);
export const validPath = (path: string) => {
  if (path === "SKILL.md") return true;
  const match = /^references\/([a-z0-9][a-z0-9_-]{0,58})\.md$/.exec(path);
  return match !== null && !WINDOWS_RESERVED.test(match[1]!);
};
// eslint-disable-next-line no-control-regex -- Control characters are explicitly excluded by the package format.
const safeCharacters = (text: string) => !/[\u0000-\u0009\u000b-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\p{Surrogate}]/u.test(text);
const noExternalMarkup = (text: string) =>
  !/<!--|<![a-z[]|<\/?[a-z][^>\n]*>|(?:[a-z][a-z0-9+.-]*:\/\/|\b[a-z][a-z0-9+.-]*:(?=[a-z0-9/%?@])|\bwww\.)|^\s*\[[^\]\n]+\]:/im.test(text) &&
  !/\]\s*\(/.test(text.replace(/\[[^\]\n]+\]\((references\/[a-z0-9][a-z0-9_-]{0,58}\.md)\)/g, (link, path: string) => validPath(path) ? "" : link));
const safeMetadata = z.string().min(1).refine((value) => value.trim().length > 0 && safeCharacters(value) && noExternalMarkup(value));
export const nameSchema = z.string().refine(validName);
export const versionSchema = z.string().regex(VERSION);
export const hashSchema = z.string().regex(HASH);
const commitSchema = z.string().regex(/^[a-f0-9]{40}$/);
const dateSchema = z.iso.date();
const toolSchema = z.string().max(80).regex(/^blender_[a-z0-9_]+$/);
const unique = <T>(values: T[]) => new Set(values).size === values.length;
const filePathSchema = z.string().refine(validPath);
const fileSizeSchema = z.number().int().min(1).max(24 * KiB);
export const requiresSchema = z.object({
  min_bridge_protocol: z.string().regex(PROTOCOL),
  tools: z.array(toolSchema).max(100).refine(unique),
  optional_tools: z.array(toolSchema).max(100).refine(unique),
  skills: z.array(nameSchema).max(MAX_PACKAGES).refine(unique)
}).strict().refine(({ tools, optional_tools }) => !optional_tools.some((tool) => tools.includes(tool)));

const fileSchema = z.object({ path: filePathSchema, bytes: fileSizeSchema, sha256: hashSchema }).strict();
export const manifestSchema = z.object({
  format: z.literal("bridge-skill-package/1"),
  name: nameSchema,
  version: versionSchema,
  description: safeMetadata.refine((description) => [...description].length <= 400),
  license: z.literal("MIT"),
  language: z.literal("en"),
  provenance: safeMetadata.max(2048),
  bridge_reference: commitSchema,
  requires: requiresSchema,
  files: z.array(fileSchema).min(1).max(7).refine((files) =>
    files[0]?.path === "SKILL.md" && files.every(({ path }, i) => i === 0 || files[i - 1]!.path < path))
}).strict();
export const approvedSchema = z.object({ by: safeMetadata.max(128), on: dateSchema }).strict();
export const sourceSchema = z.object({ release: versionSchema, commit: commitSchema }).strict();
const indexPackageSchema = z.object({
  name: nameSchema,
  version: versionSchema,
  package_sha256: hashSchema,
  bytes: z.number().int().min(1).max(64 * KiB),
  files: z.number().int().min(2).max(8),
  approved: approvedSchema
}).strict();
export const indexSchema = z.object({
  format: z.literal("bridge-skill-index/1"),
  release: versionSchema,
  commit: commitSchema,
  packages: z.array(indexPackageSchema).max(MAX_PACKAGES).refine((packages) =>
    packages.every(({ name }, i) => i === 0 || packages[i - 1]!.name < name))
}).strict();
export const approvalsSchema = z.object({
  approvals: z.array(z.object({
    name: nameSchema, version: versionSchema, package_sha256: hashSchema,
    approved_by: safeMetadata.max(128), approved_on: dateSchema
  }).strict()).max(MAX_PACKAGES).refine((entries) => unique(entries.map(({ name }) => name)))
}).strict();
export type Manifest = z.infer<typeof manifestSchema>;
export type Index = z.infer<typeof indexSchema>;
export type IndexPackage = z.infer<typeof indexPackageSchema>;

export const hash = (bytes: string | Buffer) => createHash("sha256").update(bytes).digest("hex");
export const packageDigest = (files: ReadonlyMap<string, Buffer>) =>
  hash([...files].sort(([a], [b]) => Buffer.compare(Buffer.from(a), Buffer.from(b)))
    .map(([path, bytes]) => path + "\0" + hash(bytes) + "\n").join(""));
export const canonicalJson = (value: unknown) => JSON.stringify(value, null, 2) + "\n";

export function decodeText(bytes: Buffer): string {
  const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
  if (!text.endsWith("\n") || text.endsWith("\n\n") || !safeCharacters(text)) throw new Error("text_format");
  return text;
}

export function decodeSkill(bytes: Buffer): string {
  const text = decodeText(bytes);
  if (!noExternalMarkup(text)) throw new Error("text_markup");
  return text;
}

export function parseCanonical<T>(bytes: Buffer, schema: z.ZodType<T>): T {
  const raw = decodeText(bytes);
  const parsed = schema.parse(JSON.parse(raw));
  // The parsed schema's property order is the format order. Re-encoding detects duplicate
  // keys as well as noncanonical whitespace, order, escapes or line endings.
  if (canonicalJson(parsed) !== raw) throw new Error("json_not_canonical");
  return parsed;
}
