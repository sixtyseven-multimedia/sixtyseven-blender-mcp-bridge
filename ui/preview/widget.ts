import { MAX_IMAGE_BASE64, MAX_IMAGE_BYTES, MAX_IMAGE_EDGE } from "../../src/tools/preview-limits.js";
import "./ohne-eval.js";
import { App, PostMessageTransport } from "@modelcontextprotocol/ext-apps";

type ImageData = { base64: string; mimeType: "image/png" | "image/jpeg"; sha256: string; width: number; height: number };
type Saved = { hash: string; fileId: string; status: "pending" | "shared" };
type State = { modelContent?: string; privateContent?: Saved; imageIds?: string[] };
type SavedRead = { kind: "absent" | "invalid" } | { kind: "valid"; value: Saved; imageIds: string[] };
interface Host {
  toolResponseMetadata?: unknown;
  widgetState?: unknown;
  uploadFile?: (file: File) => Promise<{ fileId?: string }>;
  setWidgetState?: (state: State) => void;
}
declare global { interface Window { openai?: Host } }


const image = document.querySelector<HTMLImageElement>("#preview")!;
const button = document.querySelector<HTMLButtonElement>("#share")!;
const status = document.querySelector<HTMLElement>("#status")!;
const identity = document.querySelector<HTMLElement>("#identity")!;
const diagnostic = document.querySelector<HTMLElement>("#diagnostic")!;
let current: ImageData | undefined;
let file: File | undefined;
let fileId: string | undefined;
let ready = false;
let busy = false;
let uncertain = false;
let conflicted = false;
let state = "loading";
const texts: Record<string, string> = {
  loading: "Loading preview…", ready: "Ready to share.", unavailable: "Sharing is unavailable in this host.",
  invalid: "Preview cannot be displayed or verified. Sharing is disabled.",
  uploading: "Uploading…", upload_failed: "Upload failed. No automatic retry was made.",
  pending: "Uploaded, but sharing was not confirmed. Retry sharing with the same uploaded file.",
  shared: "Shared with ChatGPT. Ask your question in the next message. This does not confirm that the model sees the image.",
  unknown: "Previous upload state is unclear. A new upload may duplicate an earlier transfer."
};
function show(next: string) {
  if (conflicted) { next = "invalid"; ready = false; }
  state = next;
  status.textContent = texts[next] ?? texts.invalid!;
  status.dataset.state = next;
  diagnostic.textContent = `State: ${next}`;
  button.disabled = busy || !ready || next === "shared" || next === "invalid" || !functions();
  button.textContent = next === "pending" ? "Retry sharing uploaded image" :
    next === "unknown" ? "Upload again (may duplicate)" : "Share image with model";
}
function functions() { return typeof window.openai?.uploadFile === "function" && typeof window.openai?.setWidgetState === "function"; }
const bytesFrom = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
async function hash(bytes: Uint8Array<ArrayBuffer>) {
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(digest, (b) => b.toString(16).padStart(2, "0")).join("");
}
function readSaved(): SavedRead {
  try {
    const raw = window.openai?.widgetState;
    if (raw === undefined || raw === null) return { kind: "absent" };
    if (typeof raw !== "object" || Array.isArray(raw)) return { kind: "invalid" };
    const stateRecord = raw as Record<string, unknown>;
    if (!Object.hasOwn(stateRecord, "privateContent")) return { kind: "absent" };
    const value = stateRecord.privateContent;
    if (!value || typeof value !== "object" || Array.isArray(value)) return { kind: "invalid" };
    const p = value as Record<string, unknown>;
    if (typeof p.hash !== "string" || p.hash !== current?.sha256 || typeof p.fileId !== "string" || !p.fileId.trim() ||
        p.fileId.trim() !== p.fileId || (p.status !== "pending" && p.status !== "shared")) return { kind: "invalid" };
    const ids = stateRecord.imageIds;
    if (ids !== undefined && (!Array.isArray(ids) || !ids.every((id): id is string => typeof id === "string"))) return { kind: "invalid" };
    return { kind: "valid", value: { hash: p.hash, fileId: p.fileId, status: p.status }, imageIds: (ids ?? []) as string[] };
  } catch { return { kind: "invalid" }; }
}
function restore() {
  if (conflicted) { show("invalid"); return; }
  if (!ready || !current || busy) return;
  const stored = readSaved();
  if (stored.kind === "valid") {
    fileId = stored.value.fileId;
    show(stored.value.status === "shared" && stored.imageIds.includes(fileId) ? "shared" : "pending");
  } else if (stored.kind === "invalid") {
    uncertain = true;
    show("unknown");
  } else if (!functions()) show("unavailable");
  else if (!fileId && state !== "upload_failed") show(uncertain ? "unknown" : "ready");
}
function find(data: unknown): ImageData | undefined {
  if (!data || typeof data !== "object") return;
  const r = data as Record<string, unknown>;
  const m = (r._meta ?? r) as Record<string, unknown>;
  const v = m["blenderBridge/image"] as Partial<ImageData> | undefined;
  if (v && typeof v.base64 === "string" && v.base64.length <= MAX_IMAGE_BASE64 &&
      (v.mimeType === "image/png" || v.mimeType === "image/jpeg") &&
      typeof v.sha256 === "string" && /^[0-9a-f]{64}$/.test(v.sha256) &&
      Number.isInteger(v.width) && Number.isInteger(v.height) &&
      v.width! >= 64 && v.width! <= MAX_IMAGE_EDGE && v.height! >= 64 && v.height! <= MAX_IMAGE_EDGE) return v as ImageData;
}
async function receive(value: unknown) {
  const data = find(value);
  if (!data) { if (!current) show("invalid"); return; }
  if (current) {
    if (data.sha256 !== current.sha256 || data.base64 !== current.base64 || data.mimeType !== current.mimeType) {
      conflicted = true; show("invalid");
    }
    return;
  }
  current = data;
  try {
    const bytes = bytesFrom(data.base64);
    if (bytes.byteLength > MAX_IMAGE_BYTES) throw new Error();
    file = new File([bytes], data.mimeType === "image/png" ? "preview.png" : "preview.jpg", { type: data.mimeType });
    const url = `data:${data.mimeType};base64,${data.base64}`;
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve(); image.onerror = () => reject(new Error()); image.src = url;
    });
    const displayed = image.getAttribute("src")!;
    if (await hash(bytesFrom(displayed.slice(displayed.indexOf(",") + 1))) !== data.sha256 ||
        image.naturalWidth !== data.width || image.naturalHeight !== data.height) throw new Error();
    if (conflicted) return;
    ready = true;
    identity.textContent = `${data.width} × ${data.height} · ${data.mimeType} · ${data.sha256.slice(0, 12)}`;
    // sessionStorage is only a duplicate-upload warning, never evidence of a completed share.
    try { uncertain = sessionStorage.getItem(`preview-upload:${data.sha256}`) === "started"; } catch { /* optional host storage */ }
    restore();
  } catch { ready = false; show("invalid"); }
}
function persist(statusName: string, images: string[]) {
  if (!fileId || !current || (conflicted && images.length > 0)) return false;
  const next: State = { modelContent: images.length ? "A preview image was shared." : "",
    privateContent: { hash: current.sha256, fileId, status: statusName === "shared" ? "shared" : "pending" }, imageIds: images };
  try {
    window.openai!.setWidgetState!(next);
    const stored = readSaved();
    return stored.kind === "valid" && stored.value.fileId === fileId && stored.value.status === statusName &&
      (!images.length || stored.imageIds.includes(fileId));
  } catch { return false; }
}
async function share() {
  if (conflicted || busy || !ready || !file || !current || !functions() || state === "shared") return;
  busy = true; show(fileId ? "pending" : "uploading");
  try {
    // Hash the displayed bytes again immediately before any transfer.
    const src = image.getAttribute("src") ?? "";
    if (await hash(bytesFrom(src.slice(src.indexOf(",") + 1))) !== current.sha256 ||
        await hash(new Uint8Array(await file.arrayBuffer())) !== current.sha256) {
      ready = false; show("invalid"); return;
    }
    if (conflicted) return;
    if (!fileId) {
      try { sessionStorage.setItem(`preview-upload:${current.sha256}`, "started"); } catch { /* no promise of persistence */ }
      uncertain = true;
      const uploaded = await window.openai!.uploadFile!(file);
      if (typeof uploaded?.fileId !== "string" || !uploaded.fileId) throw new Error();
      fileId = uploaded.fileId;
      persist("pending", []); // preserve the ID before attempting model-context attachment
    }
    show(persist("shared", [fileId]) ? "shared" : "pending");
  } catch { show(fileId ? "pending" : "upload_failed"); }
  finally { busy = false; show(state); }
}
button.addEventListener("click", () => { void share(); });
window.addEventListener("openai:set_globals", () => {
  if (window.openai?.toolResponseMetadata) void receive(window.openai.toolResponseMetadata);
  restore();
});
const app = new App({ name: "blender-preview", version: "1.0.0" }, {}, { autoResize: true });
app.ontoolinput = () => {};
app.ontoolresult = (r) => { void receive(r); };
app.ontoolcancelled = () => { ready = false; show("invalid"); };
app.onteardown = async () => ({});
show("loading");
void app.connect(new PostMessageTransport(window.parent, window.parent), { timeout: 10000 }).then(() => {
  setTimeout(() => { if (!current) show("invalid"); }, 10000);
}, () => { if (!current) show("invalid"); });
if (window.openai?.toolResponseMetadata) void receive(window.openai.toolResponseMetadata);
