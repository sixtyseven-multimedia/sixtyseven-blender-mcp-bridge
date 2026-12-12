import { expect, it } from "vitest";
import { renderPreviewSchema } from "../../src/bridge/schemas.js";
import { manageImages } from "../../src/bridge/image-schemas.js";
import { materialLibrary } from "../../src/bridge/material-library-schemas.js";
import { previewUiTool } from "../../src/tools/preview-ui.js";
import { createLogger } from "../../src/logger.js";

it("bounds scans and distinguishes planning from applying a set", () => {
  expect(manageImages.safeParse({ action: "scan", limit: 64 }).success).toBe(true);
  expect(manageImages.safeParse({ action: "scan", limit: 65 }).success).toBe(false);
  const plan = { action: "from_texture_set", name: "Oak", set_key: "textures/oak", mapping: "box", real_size_m: [2,1] };
  expect(materialLibrary.safeParse(plan).success).toBe(true);
  expect(materialLibrary.safeParse({ ...plan, validate_only: false }).success).toBe(false);
  expect(materialLibrary.safeParse({ ...plan, real_size_m: [0,1] }).success).toBe(false);
  expect(materialLibrary.safeParse({ ...plan, validate_only: false, height: "bump", operation_id: "oak",
    expected_session_id: "00000000-0000-4000-8000-000000000001" }).success).toBe(true);
});

it("applies identical modeling constraints on both preview routes", () => {
  const valid = { view_mode: "matcap", matcap: "stripes_h", views: ["iso","custom"], azimuth_deg: 30,
    elevation_deg: -10, section: { axis:"y", offset:0, keep:"positive" }, frame_names:["Cube"], cavity:true };
  for (const schema of [renderPreviewSchema, previewUiTool.inputSchema]) {
    expect(schema.safeParse(valid).success).toBe(true);
    for (const patch of [{focus_names:["Cube"]},{view:"front"},{view_mode:"material"},{views:["front"]},
      {elevation_deg:90},{section:{...valid.section, axis:"w"}},{view_mode:"scene"}]) {
      expect(schema.safeParse({...valid,...patch}).success).toBe(false);
    }
  }
});

it("logs package paths without arbitrary filesystem paths or content", () => {
  const lines: string[] = [];
  const log = createLogger("info", line => lines.push(line));
  for (const path of ["references/model.md", "C:/private.md", "../private.md"]) {
    log.info("skill_get", { path, name:"modeling-core", version:"0.1", package_sha256:"a".repeat(64), content:"secret" });
  }
  expect(lines[0]).toContain("references/model.md");
  expect(lines.join("")).not.toMatch(/private|secret/);
});
