import { UI_PREVIEW } from "../../src/tools/preview-limits.js";
import "./ohne-eval.js";
import { App, PostMessageTransport } from "@modelcontextprotocol/ext-apps";

type ImageData = { base64: string; mimeType: typeof UI_PREVIEW.mimeType; sha256: string; width: number; height: number };
type Entry = { id: string; slot?: string; label?: string; created_at?: string; image: ImageData; url: string };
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
const nav = document.querySelector<HTMLElement>("#gallery")!;
const prevButton = document.querySelector<HTMLButtonElement>("#prev")!;
const nextButton = document.querySelector<HTMLButtonElement>("#next")!;
const position = document.querySelector<HTMLElement>("#position")!;
const strip = document.querySelector<HTMLElement>("#strip")!;
let entries: Entry[] = [];
let own: Entry | undefined;
let viewing: Entry | undefined;
let current: ImageData | undefined;
let file: File | undefined;
let fileId: string | undefined;
let ready = false;
let busy = false;
let uncertain = false;
let conflicted = false;
let state = "loading";
let autoShared = false;
let results = 0;
let galleryNote = "none";
const instance = Math.random().toString(36).slice(2, 6).toUpperCase();
const explain = document.querySelector<HTMLElement>("#explain")!;
const texts: Record<string, string> = {
  loading: "Loading preview…", ready: "Ready to share.", unavailable: "Sharing is unavailable in this host.",
  invalid: "Preview cannot be displayed or verified. Sharing is disabled.",
  auto_shared: "Already returned to the model with this result. No click is needed.",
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
  diagnostic.textContent = `State: ${next} · instance ${instance} · results ${results} · gallery ${galleryNote}`;
  // Sharing always refers to this result's own image, never to an earlier gallery entry.
  button.disabled = busy || !ready || next === "shared" || next === "invalid" || !functions() || viewing !== own;
  button.hidden = next === "auto_shared";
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
  // share_with_model already put this render into the model's result; a click would only duplicate it.
  if (autoShared) { show("auto_shared"); return; }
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
function metaOf(data: unknown): Record<string, unknown> | undefined {
  if (!data || typeof data !== "object") return;
  const r = data as Record<string, unknown>;
  const m = r._meta ?? r;
  return m && typeof m === "object" ? m as Record<string, unknown> : undefined;
}
function find(data: unknown): ImageData | undefined {
  return valid(metaOf(data)?.["blenderBridge/image"]);
}
function valid(value: unknown): ImageData | undefined {
  const v = value as Partial<ImageData> | undefined;
  if (v && typeof v === "object" && typeof v.base64 === "string" && v.base64.length <= UI_PREVIEW.maxBase64 &&
      v.mimeType === UI_PREVIEW.mimeType &&
      typeof v.sha256 === "string" && /^[0-9a-f]{64}$/.test(v.sha256) &&
      Number.isInteger(v.width) && Number.isInteger(v.height) &&
      v.width! >= 64 && v.width! <= UI_PREVIEW.maxEdge && v.height! >= 64 && v.height! <= UI_PREVIEW.maxEdge) {
    return { base64: v.base64, mimeType: v.mimeType, sha256: v.sha256, width: v.width!, height: v.height! };
  }
}
const text = (value: unknown, max: number) => typeof value === "string" && value.length > 0 && value.length <= max ? value : undefined;
const describe = (entry: Entry) => [entry.label, entry.slot && `slot ${entry.slot}`].filter(Boolean).join(" · ");
async function gallery(value: unknown, data: ImageData) {
  const g = metaOf(value)?.["blenderBridge/gallery"] as Record<string, unknown> | undefined;
  const url = `data:${data.mimeType};base64,${data.base64}`;
  own = viewing = { id: "", image: data, url };
  entries = [own];
  if (!g || typeof g !== "object" || !Array.isArray(g.entries) || g.entries.length > 32) { galleryNote = g ? "malformed" : "none"; return; }
  const list: Entry[] = [];
  let found = false;
  for (const raw of g.entries as Record<string, unknown>[]) {
    if (!raw || typeof raw !== "object" || typeof raw.id !== "string" || !/^[0-9a-f]{8}$/.test(raw.id)) continue;
    const meta = { id: raw.id, ...(text(raw.slot, 32) ? { slot: raw.slot as string } : {}),
      ...(text(raw.label, 80) ? { label: raw.label as string } : {}) };
    if (raw.id === g.current && raw.sha256 === data.sha256 && !found) {
      found = true; own = viewing = { ...meta, image: data, url }; list.push(own); continue;
    }
    const image = valid(raw);
    if (!image) continue;
    try {
      const bytes = bytesFrom(image.base64);
      // Only verified JPEG bytes are shown; anything else is silently left out of the strip.
      if (bytes.byteLength > UI_PREVIEW.maxBytes || bytes[0] !== 255 || bytes[1] !== 216 ||
          await hash(bytes) !== image.sha256) continue;
      list.push({ ...meta, image, url: `data:${image.mimeType};base64,${image.base64}` });
    } catch { /* skip malformed entry */ }
  }
  galleryNote = `${list.length}/${g.entries.length} verified${found ? "" : ", own entry missing"}`;
  if (!found || list.length < 2 || conflicted) return;
  entries = list;
  strip.replaceChildren(...entries.map((entry, index) => {
    const thumb = document.createElement("button");
    thumb.type = "button";
    thumb.className = "thumb";
    thumb.setAttribute("aria-label", `Render ${index + 1}${describe(entry) ? ": " + describe(entry) : ""}`);
    const img = document.createElement("img");
    img.alt = ""; img.src = entry.url;
    thumb.append(img);
    thumb.addEventListener("click", () => select(index));
    return thumb;
  }));
  nav.hidden = false;
  select(entries.indexOf(own));
}
function select(index: number) {
  const entry = entries[index];
  if (!entry || busy) return;
  viewing = entry;
  image.onload = null; image.onerror = null;
  if (image.getAttribute("src") !== entry.url) image.src = entry.url;
  const isOwn = entry === own;
  position.textContent = `${index + 1} / ${entries.length}${isOwn ? " · this result" : ""}${describe(entry) ? " · " + describe(entry) : ""}`;
  identity.textContent = `${entry.image.width} × ${entry.image.height} · ${entry.image.mimeType} · ${entry.image.sha256.slice(0, 12)}`;
  prevButton.disabled = index === 0; nextButton.disabled = index === entries.length - 1;
  strip.querySelectorAll("button").forEach((b, i) => { b.setAttribute("aria-current", String(i === index)); });
  show(state);
}
const step = (delta: number) => { const i = entries.indexOf(viewing!); if (i >= 0) select(i + delta); };
prevButton.addEventListener("click", () => step(-1));
nextButton.addEventListener("click", () => step(1));
document.addEventListener("keydown", (event) => {
  if (nav.hidden) return;
  if (event.key === "ArrowLeft") step(-1);
  if (event.key === "ArrowRight") step(1);
});
async function receive(value: unknown) {
  results++;
  const data = find(value);
  if (!data) { if (!current) show("invalid"); return; }
  if (current) {
    if (data.sha256 !== current.sha256 || data.base64 !== current.base64 || data.mimeType !== current.mimeType) {
      conflicted = true; show("invalid");
    }
    return;
  }
  current = data;
  autoShared = metaOf(value)?.["blenderBridge/sharedWithModel"] === true;
  if (autoShared) explain.textContent = "This render was returned to the model together with this result.";
  try {
    const bytes = bytesFrom(data.base64);
    if (bytes.byteLength > UI_PREVIEW.maxBytes) throw new Error();
    file = new File([bytes], "preview.jpg", { type: data.mimeType });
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
    await gallery(value, data);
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
  if (conflicted || busy || autoShared || !ready || !file || !current || !functions() || state === "shared" || viewing !== own) return;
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
