import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";

const [root, expectedA, expectedB] = process.argv.slice(2);
const worktree = process.cwd();
const launcher = resolve("docs/evidence/h9/Q2-delta-ab/connector.mjs");
const binary = "F:/portable_software/Blender/5.3.0/blender.exe";
const result = [];
let previous;
for (const [arm,expected] of [["arm-a",+expectedA],["arm-b",+expectedB]]) {
  const client=new Client({name:"h9-isolated-connector-check",version:"0.1.0"});
  try {
    await client.connect(new StdioClientTransport({command:process.execPath,args:[launcher,root,arm,binary,worktree]}));
    const list=await client.listTools();
    if(previous) assert.deepEqual(list,previous);
    previous=list;
    const skill=await client.callTool({name:"blender_list_skills",arguments:{}});
    const skills=skill.structuredContent.result.skills;
    const status=await client.callTool({name:"blender_get_status",arguments:{}});
    const data=status.structuredContent.result;
    assert.equal(list.tools.length,62);
    assert.equal(data.blend_filepath,"neutral-start.blend");
    assert.equal(data.protocol_version,"1.2.0");
    assert.equal(skills.filter(item=>item.status==="ready").length,expected);
    result.push({arm,tools:62,ready:expected,protocol:data.protocol_version,scene:data.blend_filepath,session:data.session_id});
  } finally { await client.close(); }
}
assert.notEqual(result[0].session,result[1].session);
console.log(JSON.stringify(result.map(({session,...row})=>row),null,2));
