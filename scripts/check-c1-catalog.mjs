import assert from "node:assert/strict";
import { checkCatalogBudget } from "./check-catalog-budget.mjs";
import { readFileSync } from "node:fs";
import { PassThrough } from "node:stream";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";

const source = process.argv.includes("--source");
const root = new URL(source ? "../src/" : "../dist/", import.meta.url);
const extension = source ? "ts" : "js";
const load = name => import(new URL(`${name}.${extension}`, root));
const [{ loadConfig }, { BlenderBridgeClient }, { registerTools }, { createSdkServer }] = await Promise.all([
  load("config"), load("bridge/client"), load("tools/register-tools"), load("sdk/adapter")
]);
const policy = JSON.parse(readFileSync(new URL("../contract/c1-published-input-keywords.json", import.meta.url), "utf8"));
const allowed = new Set([...policy.schemaMaps, ...policy.schemaChildren, ...policy.values]);
const object = value => value !== null && typeof value === "object" && !Array.isArray(value);

function checkNode(schema, path) {
  assert.ok(object(schema), `${path}: expected an object schema`);
  for (const [key, value] of Object.entries(schema)) {
    const childPath = `${path}/${key}`;
    assert.ok(allowed.has(key), `${childPath}: unapproved published input keyword`);
    if (policy.schemaMaps.includes(key)) {
      assert.ok(object(value), `${childPath}: expected a property map`);
      for (const [name, child] of Object.entries(value)) checkNode(child, `${childPath}/${name}`);
    } else if (policy.schemaChildren.includes(key) && !(key === "additionalProperties" && typeof value === "boolean")) {
      checkNode(value, childPath);
    }
  }
}

function checkCatalog(tools, count) {
  assert.equal(tools.length, count);
  assert.equal(new Set(tools.map(tool => tool.name)).size, count);
  for (const tool of tools) {
    assert.equal(tool.inputSchema.type, "object", tool.name);
    checkNode(tool.inputSchema, `${tool.name}/inputSchema`);
  }
}

for (const preview of ["on", "off"]) {
  const config = loadConfig({
    BLENDER_BRIDGE_TOKEN: "catalog-check-only", BLENDER_BRIDGE_URL: "http://127.0.0.1:1", BLENDER_PREVIEW_UI: preview
  });
  const bridge = new BlenderBridgeClient({
    bridgeUrl: config.blenderBridgeUrl, token: config.blenderBridgeToken,
    commandTimeoutMs: config.commandTimeoutMs, renderTimeoutMs: config.renderTimeoutMs
  });
  const server = createSdkServer("0.1.0", "Catalog contract check", "");
  registerTools(server, bridge, config);
  const input = new PassThrough();
  const output = new PassThrough();
  const connection = server.prepareStdio(input, output, 32 * 1024 * 1024);
  const client = new Client({ name: "c1-catalog-check", version: "1" });
  try {
    await connection.connect();
    await client.connect(new StdioServerTransport(output, input));
    const { tools, nextCursor } = await client.listTools();
    const widget = preview === "on";
    const count = widget ? 67 : 66;
    assert.equal(nextCursor, undefined);
    assert.equal(tools.some(tool => tool.name === "blender_show_preview"), widget);
    checkCatalog(tools, count);
    checkCatalogBudget(tools, preview);

    const mutant = structuredClone(tools);
    const measure = mutant.find(tool => tool.name === "blender_measure");
    measure.inputSchema.properties.queries.items.oneOf = [{ type: "object" }];
    assert.throws(() => checkCatalog(mutant, count), /blender_measure\/inputSchema\/properties\/queries\/items\/oneOf/);
    delete measure.inputSchema.properties.queries.items.oneOf;
    measure.inputSchema.properties.queries.items.futureKeyword = true;
    assert.throws(() => checkCatalog(mutant, count), /futureKeyword/);
    console.log(`C1 published input catalog: ${preview}, ${count} tools; nested oneOf and unknown-keyword mutants rejected`);
  } finally {
    await client.close();
    await connection.close();
  }
}
