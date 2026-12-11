import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";

const endpoint = process.argv[2];
if (!endpoint || process.argv.length !== 3) {
  throw new Error("Usage: node scripts/check-h9-discovery.mjs <authorized MCP endpoint>");
}
const reference = JSON.parse(readFileSync(new URL("../tests/reference/stdio-publication.json", import.meta.url), "utf8"));
const expected = new Set([...reference.tools.map(tool => tool.name),
  "blender_show_preview", "blender_list_skills", "blender_get_skill"]);
const credential = process.env.H9_DISCOVERY_BEARER;
const transport = new StreamableHTTPClientTransport(new URL(endpoint), credential
  ? { requestInit: { headers: { Authorization: "Bearer " + credential } } }
  : undefined);
const client = new Client({ name: "h9-discovery-evidence", version: "1.0.0" });
const tools = [];
try {
  await client.connect(transport);
  const cursors = new Set();
  let cursor;
  do {
    const page = await client.listTools(cursor ? { cursor } : undefined);
    tools.push(...page.tools);
    cursor = page.nextCursor;
    assert.ok(!cursors.has(cursor), "Repeated discovery cursor");
    if (cursor) cursors.add(cursor);
  } while (cursor);
  const unique = new Set(tools.map(tool => tool.name));
  assert.equal(unique.size, tools.length, "Duplicate tool names in connector result");
  assert.deepEqual([...unique].filter(name => expected.has(name)).sort(), [...expected].sort());
  for (const tool of tools.filter(item => expected.has(item.name))) {
    assert.equal(tool.inputSchema.type, "object", `${tool.name}: missing input schema`);
  }
  console.log(JSON.stringify({ expected: expected.size, discovered: tools.filter(tool => expected.has(tool.name))
    .map(tool => ({ name: tool.name, inputSchema: tool.inputSchema })) }, null, 2));
} finally {
  await client.close();
}
