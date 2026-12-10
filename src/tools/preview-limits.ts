export const NATIVE_PREVIEW = { maxEdge: 2048, maxBytes: 4 * 1024 * 1024, formats: ["jpeg", "png"] } as const;

const uiMaxBytes = 256 * 1024;
export const UI_PREVIEW = {
  maxEdge: 2048,
  maxBytes: uiMaxBytes,
  maxBase64: 4 * Math.ceil(uiMaxBytes / 3),
  format: "jpeg",
  mimeType: "image/jpeg"
} as const;
