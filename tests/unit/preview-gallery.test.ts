import { describe, expect, it } from "vitest";
import { PreviewGalleries, GALLERY_LIMITS } from "../../src/tools/preview-gallery.js";

const image = (bytes: number, tag = "a") => ({ base64: tag, mimeType: "image/jpeg", sha256: tag.padEnd(64, "0"), width: 64, height: 64, bytes });

describe("preview gallery", () => {
  it("appends, replaces a slot in place and keeps galleries apart", () => {
    const g = new PreviewGalleries();
    const a = g.add("recent", image(10), { slot: "before" });
    const b = g.add("recent", image(10));
    expect(b.entries.map(e => e.id)).toEqual([a.entry.id, b.entry.id]);
    const c = g.add("recent", image(10, "c"), { slot: "before", label: "v2" });
    expect(c.replaced).toBe(true);
    expect(c.entries.map(e => e.id)).toEqual([c.entry.id, b.entry.id]);
    expect(c.entries[0]!.label).toBe("v2");
    expect(g.add("other", image(10)).entries).toHaveLength(1);
    expect(new Set([a.entry.id, b.entry.id, c.entry.id]).size).toBe(3);
  });

  it("drops the oldest entries by count, bytes and age but never the current one", () => {
    let now = 0;
    const g = new PreviewGalleries({ ...GALLERY_LIMITS, maxEntries: 3, maxBytes: 100 }, () => now);
    const ids: string[] = [];
    for (let i = 0; i < 4; i++) { now += 1; ids.push(g.add("r", image(10)).entry.id); }
    now += 1;
    let last = g.add("r", image(10));
    expect(last.entries.map(e => e.id)).toEqual([ids[2], ids[3], last.entry.id]);
    now += 1;
    last = g.add("r", image(85));
    expect(last.entries.map(e => e.bytes)).toEqual([10, 85]);
    now += 1;
    const huge = g.add("r", image(500));
    expect(huge.entries).toEqual([huge.entry]);
    now += GALLERY_LIMITS.windowMs + 1;
    expect(g.add("r", image(1)).entries).toHaveLength(1);
  });

  it("bounds the number of galleries, evicting the least recently used", () => {
    const g = new PreviewGalleries({ ...GALLERY_LIMITS, maxGalleries: 2 });
    g.add("a", image(1)); g.add("b", image(1)); g.add("a", image(1)); g.add("c", image(1));
    expect(g.add("a", image(1)).entries).toHaveLength(3);
    expect(g.add("b", image(1)).entries).toHaveLength(1);
  });
});
