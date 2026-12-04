// Schutzprüfung der Token-Datei (TS1 bis TS8). Fail-closed: Was nicht nachweislich in Ordnung ist, wird abgewiesen.
// Unter Windows liefert ein einmaliger Aufruf von Windows PowerShell nur Fakten; er liest nie den Dateiinhalt.
// Die Entscheidung trifft die reine Funktion decideWindowsFacts.
import { spawn } from "node:child_process";
import { lstatSync, readFileSync, realpathSync } from "node:fs";
import { dirname } from "node:path";

export type TokenFinding = "ts1" | "ts2" | "ts3" | "ts4" | "ts5" | "ts6" | "ts7" | "ts8";

/** Reihenfolge, in der bei mehreren Befunden einer gemeldet wird. */
const REPORT_ORDER: readonly TokenFinding[] = ["ts4", "ts6", "ts3", "ts1", "ts2", "ts5", "ts7", "ts8"];

export const COLLECTOR_TIMEOUT_MS = 5000;
const COLLECTOR_OUTPUT_LIMIT = 64 * 1024;
const SYSTEM_SID = "S-1-5-18";
const ADMINISTRATORS_SID = "S-1-5-32-544";
const SID_PATTERN = /^S-1-\d+(-\d+)+$/;

const COLLECTOR_SCRIPT = `
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
    $path = $env:BLENDER_BRIDGE_CHECK_PATH
    if (-not $path) { exit 3 }
    function Get-ObjectFacts([string]$p, [bool]$isDirectory) {
        $attributes = [IO.File]::GetAttributes($p)
        if ($isDirectory) { $security = [IO.Directory]::GetAccessControl($p, 'Access,Owner') }
        else { $security = [IO.File]::GetAccessControl($p, 'Access,Owner') }
        $sidType = [Security.Principal.SecurityIdentifier]
        $raw = New-Object Security.AccessControl.RawSecurityDescriptor($security.GetSecurityDescriptorBinaryForm(), 0)
        $present = ($null -ne $raw.DiscretionaryAcl) -and
            (($raw.ControlFlags -band [Security.AccessControl.ControlFlags]::DiscretionaryAclPresent) -ne 0)
        $rules = @(foreach ($r in $security.GetAccessRules($true, $true, $sidType)) {
            @{ sid = $r.IdentityReference.Value; allow = ($r.AccessControlType -eq 'Allow') }
        })
        @{
            owner       = $security.GetOwner($sidType).Value
            daclPresent = [bool]$present
            rules       = $rules
            reparse     = [bool]($attributes -band [IO.FileAttributes]::ReparsePoint)
            isDirectory = [bool]($attributes -band [IO.FileAttributes]::Directory)
        }
    }
    $directory = [IO.Path]::GetDirectoryName($path)
    $chain = @()
    $current = $directory
    while ($current) {
        $a = [IO.File]::GetAttributes($current)
        $chain += @{ reparse = [bool]($a -band [IO.FileAttributes]::ReparsePoint) }
        $current = [IO.Path]::GetDirectoryName($current)
        if ($chain.Count -gt 128) { exit 3 }
    }
    $info = New-Object IO.DriveInfo([IO.Path]::GetPathRoot($path))
    $result = @{
        v      = 1
        user   = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        file   = Get-ObjectFacts $path $false
        dir    = Get-ObjectFacts $directory $true
        chain  = @($chain)
        volume = @{ infoType = [string]$info.DriveType; infoFs = [string]$info.DriveFormat }
    }
    [Console]::Out.Write((ConvertTo-Json -InputObject $result -Depth 6 -Compress))
    exit 0
} catch {
    exit 3
}
`;

/** TS6, Teil 1: nur X:\...; keine UNC- oder Gerätepfade, nichts Relatives, keine Datenströme. */
export const isCanonicalWindowsPath = (path: string): boolean => {
  if (path.length > 1024 || !/^[A-Za-z]:\\/.test(path)) {
    return false;
  }
  const rest = path.slice(3);
  // eslint-disable-next-line no-control-regex
  if (rest === "" || /[\u0000-\u001f/<>:"|?*]/.test(rest)) {
    return false;
  }
  return rest.split("\\").every((part) => part !== "" && part !== "." && part !== ".." && !/[. ]$/.test(part));
};

/** TS6, Teil 2: Der aufgelöste Pfad muss dem Pfad gleichen. Erkennt subst, Junctions, Verknüpfungen, Kurznamen. */
export const resolvesToItself = (path: string, resolve: (p: string) => string = realpathSync.native): boolean => {
  try {
    return resolve(path).toLowerCase() === path.toLowerCase();
  } catch {
    return false;
  }
};

interface ObjectFacts {
  owner: string;
  daclPresent: boolean;
  rules: { sid: string; allow: boolean }[];
  reparse: boolean;
  isDirectory: boolean;
}
export interface WindowsFacts {
  v: 1;
  user: string;
  file: ObjectFacts;
  dir: ObjectFacts;
  chain: { reparse: boolean }[];
  volume: { infoType: string; infoFs: string };
}

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null;
const isSid = (value: unknown): boolean => typeof value === "string" && SID_PATTERN.test(value);
const isObjectFacts = (value: unknown): boolean =>
  isRecord(value) &&
  isSid(value.owner) &&
  typeof value.daclPresent === "boolean" &&
  typeof value.reparse === "boolean" &&
  typeof value.isDirectory === "boolean" &&
  Array.isArray(value.rules) &&
  value.rules.every((rule) => isRecord(rule) && isSid(rule.sid) && typeof rule.allow === "boolean");

export const isWindowsFacts = (value: unknown): value is WindowsFacts =>
  isRecord(value) &&
  value.v === 1 &&
  isSid(value.user) &&
  isObjectFacts(value.file) &&
  isObjectFacts(value.dir) &&
  Array.isArray(value.chain) &&
  value.chain.length > 0 &&
  value.chain.every((entry) => isRecord(entry) && typeof entry.reparse === "boolean") &&
  isRecord(value.volume) &&
  typeof value.volume.infoType === "string" &&
  typeof value.volume.infoFs === "string";

const ordered = (findings: Set<TokenFinding>): TokenFinding[] => REPORT_ORDER.filter((id) => findings.has(id));

export const decideWindowsFacts = (facts: unknown): TokenFinding[] => {
  if (!isWindowsFacts(facts) || facts.file.isDirectory) {
    return ["ts4"];
  }
  const findings = new Set<TokenFinding>();
  const allowed = new Set([facts.user, SYSTEM_SID, ADMINISTRATORS_SID]);
  const targets: [ObjectFacts, TokenFinding][] = [
    [facts.file, "ts1"],
    [facts.dir, "ts2"]
  ];
  for (const [target, rightsFinding] of targets) {
    // Jedes Erlauben für ein anderes Konto führt zur Verweigerung; Verweigern-Einträge gleichen es nicht aus.
    if (target.rules.some((rule) => rule.allow && !allowed.has(rule.sid))) {
      findings.add(rightsFinding);
    }
    if (!allowed.has(target.owner)) {
      findings.add("ts5");
    }
    if (!target.daclPresent) {
      findings.add("ts7");
    }
  }
  if (facts.file.reparse || facts.dir.reparse || facts.chain.some((entry) => entry.reparse)) {
    findings.add("ts6");
  }
  if (facts.volume.infoType !== "Fixed" || facts.volume.infoFs !== "NTFS") {
    findings.add("ts3");
  }
  return ordered(findings);
};

/**
 * Vollständig selbst aufgebaute Umgebung des Prüfprozesses (VP-5). Die leeren Einträge sind notwendig:
 * Fehlen sie, ergänzt Node/libuv unter Windows die Werte aus dem Elternprozess.
 */
export const collectorEnvironment = (path: string, parent: NodeJS.ProcessEnv): Record<string, string> | undefined => {
  const root = parent.SystemRoot ?? parent.SYSTEMROOT ?? "";
  if (!/^[A-Za-z]:\\Windows$/i.test(root)) {
    return undefined;
  }
  const system32 = `${root}\\System32`;
  return {
    SystemRoot: root,
    WINDIR: root,
    SystemDrive: root.slice(0, 2),
    TEMP: `${root}\\Temp`,
    TMP: `${root}\\Temp`,
    PATH: system32,
    PSModulePath: `${system32}\\WindowsPowerShell\\v1.0\\Modules`,
    HOMEDRIVE: "",
    HOMEPATH: "",
    LOGONSERVER: "",
    USERDOMAIN: "",
    USERNAME: "",
    USERPROFILE: system32,
    BLENDER_BRIDGE_CHECK_PATH: path
  };
};

export interface CollectorCommand {
  file: string;
  args: string[];
}

export interface CheckOptions {
  platform?: NodeJS.Platform;
  parentEnv?: NodeJS.ProcessEnv;
  /** Nur für Prüfungen: ersetzt den Prüfprozess. Im Einstieg nie gesetzt. */
  command?: CollectorCommand;
  timeoutMs?: number;
  readToken?: (path: string) => string;
}

/** Liefert die Fakten oder undefined, wenn der Prüfaufruf in irgendeiner Weise unbrauchbar war (TS4). */
export const collectWindowsFacts = (path: string, options: CheckOptions = {}): Promise<unknown> => {
  const env = collectorEnvironment(path, options.parentEnv ?? process.env);
  if (!env) {
    return Promise.resolve(undefined);
  }
  const command = options.command ?? {
    file: `${env.SystemRoot}\\System32\\WindowsPowerShell\\v1.0\\powershell.exe`,
    args: ["-NoProfile", "-NonInteractive", "-EncodedCommand", Buffer.from(COLLECTOR_SCRIPT, "utf16le").toString("base64")]
  };
  return new Promise((resolve) => {
    let settled = false;
    let size = 0;
    const chunks: Buffer[] = [];
    const finish = (value: unknown) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        resolve(value);
      }
    };
    const child = spawn(command.file, command.args, { env, shell: false, windowsHide: true, stdio: ["ignore", "pipe", "ignore"] });
    const timer = setTimeout(() => {
      child.kill();
      finish(undefined);
    }, options.timeoutMs ?? COLLECTOR_TIMEOUT_MS);
    child.on("error", () => finish(undefined));
    child.stdout.on("data", (chunk: Buffer) => {
      size += chunk.length;
      if (size > COLLECTOR_OUTPUT_LIMIT) {
        child.kill();
        finish(undefined);
        return;
      }
      chunks.push(chunk);
    });
    child.on("close", (code) => {
      if (code !== 0) {
        finish(undefined);
        return;
      }
      try {
        finish(JSON.parse(Buffer.concat(chunks).toString("utf8")) as unknown);
      } catch {
        finish(undefined);
      }
    });
  });
};

const checkPosix = (path: string): TokenFinding[] => {
  const findings = new Set<TokenFinding>();
  try {
    const user = process.getuid?.();
    const targets: [string, TokenFinding][] = [
      [path, "ts1"],
      [dirname(path), "ts2"]
    ];
    for (const [target, rightsFinding] of targets) {
      const stat = lstatSync(target);
      if (stat.isSymbolicLink()) {
        findings.add("ts6");
      }
      if (user === undefined || stat.uid !== user) {
        findings.add("ts5");
      }
      if ((stat.mode & 0o077) !== 0) {
        findings.add(rightsFinding);
      }
    }
    if (!lstatSync(path).isFile() || !resolvesToItself(path)) {
      findings.add("ts6");
    }
  } catch {
    findings.add("ts4");
  }
  return ordered(findings);
};

const checkLocation = async (path: string, options: CheckOptions): Promise<TokenFinding[]> => {
  const platform = options.platform ?? process.platform;
  if (platform === "linux" || platform === "darwin") {
    return checkPosix(path);
  }
  if (platform !== "win32") {
    return ["ts4"];
  }
  if (!isCanonicalWindowsPath(path) || !resolvesToItself(path)) {
    return ["ts6"];
  }
  return decideWindowsFacts(await collectWindowsFacts(path, options));
};

export type TokenFileResult = { ok: true; content: string } | { ok: false; findings: TokenFinding[] };

/** Prüft den Schutz und liest die Datei genau einmal. TS8: Der Verbraucher muss sie wirklich lesen können. */
export const readProtectedTokenFile = async (path: string, options: CheckOptions = {}): Promise<TokenFileResult> => {
  const findings = await checkLocation(path, options);
  if (findings.length > 0) {
    return { ok: false, findings };
  }
  try {
    const read = options.readToken ?? ((p: string) => readFileSync(p, "utf8"));
    return { ok: true, content: read(path) };
  } catch {
    return { ok: false, findings: ["ts8"] };
  }
};
