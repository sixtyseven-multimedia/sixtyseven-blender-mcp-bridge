import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const policy = JSON.parse(readFileSync(new URL("../contract/h9-catalog-budget.json", import.meta.url), "utf8"));
const bytesOf = value => Buffer.byteLength(JSON.stringify(value));

export function checkCatalogBudget(tools, mode, includeWidget = true) {
  const count = mode === "on" ? 80 : 79;
  assert.equal(tools.length, count);
  const bytes = bytesOf({ tools });
  const exportBytes = tools.filter(t => /^blender_(start|get|cancel)_export$/.test(t.name))
    .reduce((n,t) => n + bytesOf(t) + 1, 0);
  assert.ok(exportBytes <= 9000, "H12 export budget");
  console.log(`H12 ${mode}: ${bytes} bytes, export +${exportBytes}`);
  // File and scene management (OSS 1.0): four tools with their own cap, outside the frozen H11 line.
  const documentBytes = tools.filter(t => /^blender_(list_files|manage_file|manage_scenes|purge_orphans)$/.test(t.name))
    .reduce((n,t) => n + bytesOf(t) + 1, 0);
  assert.ok(documentBytes <= 9000, `File management budget: ${documentBytes}/9000 bytes`);
  console.log(`Files ${mode}: +${documentBytes} bytes`);
  // Scene controls (OSS 1.0, protocol 1.8.0): one tool with its own cap, outside the frozen H11 line.
  const controlBytes = tools.filter(t => t.name === "blender_scene_controls").reduce((n,t) => n + bytesOf(t) + 1, 0);
  assert.ok(controlBytes <= 5000, `Scene controls budget: ${controlBytes}/5000 bytes`);
  console.log(`Controls ${mode}: +${controlBytes} bytes`);
  // Append (OSS 1.0, protocol 1.9.0): two tools with their own cap, outside the frozen H11 line.
  const appendBytes = tools.filter(t => /^blender_(inspect_blend|append)$/.test(t.name)).reduce((n,t) => n + bytesOf(t) + 1, 0);
  assert.ok(appendBytes <= 7000, `Append budget: ${appendBytes}/7000 bytes`);
  console.log(`Append ${mode}: +${appendBytes} bytes`);
  assert.ok(bytes - exportBytes - documentBytes - controlBytes - appendBytes <= (mode === "on" ? 177847 : 170823) + 15000, "H11 catalog budget");
  assert.ok(bytes <= policy.catalogBytes, `Catalog budget: ${bytes}/${policy.catalogBytes} bytes`);
  if (process.argv.includes("--sizes")) console.log(JSON.stringify(Object.fromEntries(tools.map(t => [t.name, bytesOf(t)]))));
  const sizes = new Map(tools.map(tool => [tool.name, bytesOf(tool)]));
  const sizeOf = name => {
    assert.ok(sizes.has(name), `Missing budgeted tool: ${name}`);
    return sizes.get(name);
  };
  let newBytes = 0;
  let extensionBytes = 0;
  let previewBytes = 0;
  let materialPreviewBytes = 0;
  for (const [name, cap] of Object.entries(policy.tools)) {
    const size = sizeOf(name);
    assert.ok(size <= cap, `${name}: ${size}/${cap} bytes`);
    newBytes += size;
  }
  for (const [name, cap] of Object.entries(policy.extensions)) {
    const size = Math.max(0, sizeOf(name) - policy.baseline.toolBytes[name]);
    assert.ok(size <= cap, `${name}: ${size}/${cap} added bytes`);
    extensionBytes += size;
  }
  for (const name of Object.keys(policy.previewExtensions)) {
    if (name !== "blender_show_preview" || (includeWidget && mode === "on")) {
      previewBytes += Math.max(0, sizeOf(name) - policy.baseline.toolBytes[name]);
      // Keep the original material-only budget independent of H9.1 modeling options.
      // All bytes, including these fields, still count toward the extension and catalog limits.
      const legacy = structuredClone(tools.find(tool => tool.name === name));
      const props = legacy.inputSchema.properties;
      const exception = policy.modelingPreviewException;
      for (const field of exception.inputProperties) delete props[field];
      props.view.enum = props.view.enum.filter(v => !exception.viewValues.includes(v));
      const result = legacy.outputSchema?.properties?.result?.properties;
      if (result) {
        for (const field of exception.resultProperties) delete result[field];
      }
      materialPreviewBytes += Math.max(0, bytesOf(legacy) - policy.baseline.toolBytes[name]);
    }
  }
  extensionBytes += previewBytes;
  assert.ok(newBytes <= policy.newToolBytes, "New tools exceed the combined budget");
  assert.ok(materialPreviewBytes <= policy.previewExtensionBytes, "Material preview exceeds its combined budget");
  assert.ok(extensionBytes <= policy.extensionBytes, "Extensions exceed the combined budget");
  console.log(`H9 catalog ${mode}: ${count} tools, ${bytes} bytes, ${newBytes} bytes for new tools, ${extensionBytes} bytes added to existing tools`);
}
