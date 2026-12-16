import { randomUUID } from "node:crypto";

/**
 * ChatGPT keeps one widget per output template and assistant turn and remounts it
 * with only the last result. A bounded server-side history lets that last widget
 * show every recent render, so renders of one turn stay comparable.
 */
export const GALLERY_LIMITS = {
  maxEntries: 12,
  maxBytes: 1024 * 1024,
  windowMs: 30 * 60 * 1000,
  maxGalleries: 8
} as const;
export const GALLERY_DEFAULT = "recent";
export const GALLERY_NAME = /^[a-z0-9][a-z0-9_-]{0,31}$/;

export type GalleryImage = { base64: string; mimeType: string; sha256: string; width: number; height: number; bytes: number };
export type GalleryEntry = GalleryImage & { id: string; slot?: string; label?: string; createdAt: number };
export type GalleryLimits = { maxEntries: number; maxBytes: number; windowMs: number; maxGalleries: number };
export type GalleryAdd = { entry: GalleryEntry; entries: GalleryEntry[]; replaced: boolean };

export class PreviewGalleries {
  private readonly galleries = new Map<string, GalleryEntry[]>();
  constructor(private readonly limits: GalleryLimits = GALLERY_LIMITS, private readonly now: () => number = Date.now) {}

  add(name: string, image: GalleryImage, options: { slot?: string | undefined; label?: string | undefined } = {}): GalleryAdd {
    const time = this.now();
    this.expire(time);
    const entries = [...(this.galleries.get(name) ?? [])];
    this.galleries.delete(name);
    const entry: GalleryEntry = { ...image, id: randomUUID().slice(0, 8), createdAt: time,
      ...(options.slot === undefined ? {} : { slot: options.slot }),
      ...(options.label === undefined ? {} : { label: options.label }) };
    const index = options.slot === undefined ? -1 : entries.findIndex(candidate => candidate.slot === options.slot);
    if (index >= 0) entries[index] = entry; else entries.push(entry);
    const total = () => entries.reduce((sum, candidate) => sum + candidate.bytes, 0);
    while (entries.length > 1 && (entries.length > this.limits.maxEntries || total() > this.limits.maxBytes)) {
      let oldest = -1;
      for (let i = 0; i < entries.length; i++) {
        if (entries[i] !== entry && (oldest < 0 || entries[i]!.createdAt < entries[oldest]!.createdAt)) oldest = i;
      }
      entries.splice(oldest, 1);
    }
    this.galleries.set(name, entries);
    while (this.galleries.size > this.limits.maxGalleries) {
      this.galleries.delete(this.galleries.keys().next().value!);
    }
    return { entry, entries: [...entries], replaced: index >= 0 };
  }

  private expire(time: number) {
    for (const [name, entries] of this.galleries) {
      const kept = entries.filter(entry => time - entry.createdAt <= this.limits.windowMs);
      if (kept.length) this.galleries.set(name, kept); else this.galleries.delete(name);
    }
  }
}
