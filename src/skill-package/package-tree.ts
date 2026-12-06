import { spawnSync } from "node:child_process";
import { closeSync, fstatSync, lstatSync, openSync, opendirSync, readSync, realpathSync } from "node:fs";
import { isAbsolute, join, relative, resolve, sep } from "node:path";
import { decodeSkill, hash, KiB, MANIFEST, manifestSchema, packageDigest, parseCanonical, type Manifest } from "./format.js";

export class PackageError extends Error {
  constructor(readonly reason: "integrity" | "link_not_allowed" | "package_missing" | "digest_mismatch") {
    super(reason);
  }
}

// Node stat exposes symlinks and junctions but not every Windows reparse tag.
// Read the native attributes in a bounded walk before opening any package file.
const windowsAttributes = (root: string): Set<string> => {
  const script = [
    "$ErrorActionPreference='Stop'",
    "$root=[Console]::ReadLine() | ConvertFrom-Json",
    "$bad=[Collections.Generic.List[string]]::new()",
    "function Walk($path,$prefix,$depth) {",
    "  try { $a=[IO.File]::GetAttributes($path) } catch { $bad.Add($prefix); return }",
    "  if ($a -band [IO.FileAttributes]::ReparsePoint) { $bad.Add($prefix); return }",
    "  if (!($a -band [IO.FileAttributes]::Directory) -or $depth -ge 3) { return }",
    "  $n=0",
    "  foreach ($child in [IO.Directory]::EnumerateFileSystemEntries($path)) {",
    "    if (++$n -gt 128) { $bad.Add($prefix); return }",
    "    $name=[IO.Path]::GetFileName($child)",
    "    $next=if($prefix){$prefix+'/'+$name}else{$name}",
    "    Walk $child $next ($depth+1)",
    "  }",
    "}",
    "Walk $root '' 0",
    "ConvertTo-Json -Compress -InputObject @($bad.ToArray())"
  ].join("\n");
  const runner = join(process.env.SystemRoot ?? "C:\\Windows", "System32", "WindowsPowerShell", "v1.0", "powershell.exe");
  const result = spawnSync(runner, ["-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand",
    Buffer.from("[Console]::InputEncoding=[Text.Encoding]::UTF8; [Console]::OutputEncoding=[Text.Encoding]::UTF8;\n" + script, "utf16le").toString("base64")],
  { input: JSON.stringify(root) + "\n", encoding: "utf8", windowsHide: true, timeout: 10000, maxBuffer: 128 * KiB });
  if (result.status !== 0) throw new PackageError("link_not_allowed");
  const paths: unknown = JSON.parse(result.stdout.replace(/^\uFEFF/, ""));
  if (!Array.isArray(paths) || paths.some((path) => typeof path !== "string")) throw new PackageError("link_not_allowed");
  return new Set(paths as string[]);
};

export class PackageTree {
  readonly root: string;
  private readonly reparse: Set<string>;

  constructor(root: string) {
    const path = resolve(root);
    const stat = lstatSync(path);
    if (stat.isSymbolicLink()) throw new PackageError("link_not_allowed");
    if (!stat.isDirectory()) throw new PackageError("integrity");
    this.reparse = process.platform === "win32" ? windowsAttributes(path) : new Set();
    if (this.reparse.has("")) throw new PackageError("link_not_allowed");
    this.root = realpathSync.native(path);
  }

  private path(name: string, directory: boolean) {
    const parts = name ? name.split("/") : [];
    let path = this.root;
    for (const [i, component] of parts.entries()) {
      if (!component || component === "." || component === ".." || component.includes("\\") || component.includes(":")) {
        throw new PackageError("link_not_allowed");
      }
      path = join(path, component);
      const stat = lstatSync(path);
      if (stat.isSymbolicLink() || this.reparse.has(parts.slice(0, i + 1).join("/"))) throw new PackageError("link_not_allowed");
      if ((directory || i < parts.length - 1) ? !stat.isDirectory() : !stat.isFile()) throw new PackageError("integrity");
    }
    const canonical = realpathSync.native(path);
    const owned = relative(this.root, canonical);
    if (name && resolve(this.root, name) !== canonical) throw new PackageError("link_not_allowed");
    if (owned === ".." || owned.startsWith(".." + sep) || isAbsolute(owned)) throw new PackageError("link_not_allowed");
    return path;
  }

  names(name: string, limit: number): string[] {
    const dir = opendirSync(this.path(name, true));
    const names: string[] = [];
    try {
      for (let entry = dir.readSync(); entry; entry = dir.readSync()) {
        if (names.length >= limit) throw new PackageError("integrity");
        names.push(entry.name);
      }
    } finally {
      dir.closeSync();
    }
    return names.sort();
  }

  read(name: string, limit: number): Buffer {
    const path = this.path(name, false);
    if (lstatSync(path).size > limit) throw new PackageError("integrity");
    const fd = openSync(path, "r");
    try {
      const expected = fstatSync(fd).size;
      if (expected > limit) throw new PackageError("integrity");
      const bytes = Buffer.alloc(expected + 1);
      let offset = 0;
      while (offset < bytes.length) {
        const length = readSync(fd, bytes, offset, bytes.length - offset, null);
        if (!length) break;
        offset += length;
      }
      if (offset !== expected) throw new PackageError("integrity");
      return bytes.subarray(0, expected);
    } finally {
      closeSync(fd);
    }
  }
}

export interface CheckedPackage {
  manifest: Manifest;
  files: ReadonlyMap<string, Buffer>;
  bytes: number;
  digest: string;
}

export function readPackage(tree: PackageTree, name: string): CheckedPackage {
  let names: string[];
  try {
    names = tree.names(name, 3);
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") throw new PackageError("package_missing");
    throw error;
  }
  if (names.some((file) => !["SKILL.md", MANIFEST, "references"].includes(file))) throw new PackageError("integrity");
  const raw = tree.read(name + "/" + MANIFEST, 64 * KiB);
  const manifest = parseCanonical(raw, manifestSchema);
  if (manifest.name !== name) throw new PackageError("integrity");
  const references = names.includes("references") ? tree.names(name + "/references", 6).map((file) => "references/" + file) : [];
  const paths = ["SKILL.md", ...references];
  if ((names.includes("references") && references.length === 0) ||
      manifest.files.length !== paths.length ||
      manifest.files.some(({ path }, i) => path !== paths[i])) throw new PackageError("integrity");
  const files = new Map<string, Buffer>([[MANIFEST, raw]]);
  let bytes = raw.length;
  for (const file of manifest.files) {
    const content = tree.read(name + "/" + file.path, Math.min(64 * KiB - bytes, file.path === "SKILL.md" ? 16 * KiB : 24 * KiB));
    if (content.length !== file.bytes || hash(content) !== file.sha256) throw new PackageError("digest_mismatch");
    decodeSkill(content);
    files.set(file.path, content);
    bytes += content.length;
  }
  return { manifest, files, bytes, digest: packageDigest(files) };
}
