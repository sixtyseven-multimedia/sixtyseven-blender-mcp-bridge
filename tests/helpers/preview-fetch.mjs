// Test-only preloader. No sockets, credentials, or production hook. Real SDK/STDIO stays in use.
import { appendFileSync, readFileSync } from "node:fs";
globalThis.fetch = async (_url, options) => {
  const { operation } = JSON.parse(options.body);
  const { request_id } = JSON.parse(options.body);
  const fixture = JSON.parse(readFileSync(process.env.F1_FIXTURE, "utf8"));
  appendFileSync(process.env.F1_REQUESTS, operation + "\n");
  if (fixture.mode === "hang") return new Promise((_resolve, reject) => {
    options.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true });
  });
  if (fixture.mode === "modeling-rejected") return new Response(JSON.stringify({
    ok: false, request_id, error: {
      code: "VALIDATION_ERROR", message: "Modeling views require base meshes without active modifiers.",
      details: { private: fixture.marker }
    }
  }), { status: 400, headers: { "content-type": "application/json" } });
  return new Response(JSON.stringify(fixture.mode === "error" ? {
    ok: false, request_id, error: { code: "RENDER_FAILED", message: fixture.marker, details: { image: fixture.marker } }
  } : { ok: true, request_id, result: fixture.result, warnings: [fixture.marker] }), {
    status: fixture.mode === "error" ? 409 : 200, headers: { "content-type": "application/json" }
  });
};
