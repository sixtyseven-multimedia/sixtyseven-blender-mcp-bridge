import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const policy = JSON.parse(readFileSync(new URL("../contract/h9-catalog-budget.json", import.meta.url), "utf8"));
const bytesOf = value => Buffer.byteLength(JSON.stringify(value));

export function checkCatalogBudget(tools, mode, includeWidget = true) {
  const count = mode === "on" ? 67 : 66;
  assert.equal(tools.length, count);
  const bytes = bytesOf({ tools });
  assert.ok(bytes <= policy.catalogBytes, `Catalog budget: ${bytes}/${policy.catalogBytes} bytes`);
  const sizes = new Map(tools.map(tool => [tool.name, bytesOf(tool)]));
  const sizeOf = name => {
    assert.ok(sizes.has(name), `Missing budgeted tool: ${name}`);
    return sizes.get(name);
  };
  let newBytes = 0;
  let extensionBytes = 0;
  let previewBytes = 0;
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
    }
  }
  extensionBytes += previewBytes;
  assert.ok(newBytes <= policy.newToolBytes, "New tools exceed the combined budget");
  assert.ok(previewBytes <= policy.previewExtensionBytes, "Material preview exceeds its combined budget");
  assert.ok(extensionBytes <= policy.extensionBytes, "Extensions exceed the combined budget");
  console.log(`H9 catalog ${mode}: ${count} tools, ${bytes} bytes, ${newBytes} bytes for new tools, ${extensionBytes} bytes added to existing tools`);
}
