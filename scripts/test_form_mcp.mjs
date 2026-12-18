import assert from 'node:assert/strict';
import {McpServer} from '@modelcontextprotocol/sdk/server/mcp.js';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {InMemoryTransport} from '@modelcontextprotocol/sdk/inMemory.js';
import {registerTools,TOOL_DEFINITIONS} from '../dist/tools/register-tools.js';
import {operationNames} from '../dist/bridge/protocol.js';
const calls=[];const server=new McpServer({name:'test',version:'1.0.0'});registerTools(server,{call:async(op,args,opts)=>{calls.push({op,args,opts});return {result:{name:'test'},warnings:[],requestId:'test'}}},{commandTimeoutMs:1000,renderTimeoutMs:1000});
const client=new Client({name:'test',version:'1.0.0'});const [a,b]=InMemoryTransport.createLinkedPair();await server.connect(a);await client.connect(b);
const cases={sweep_custom_profile:{name:'S',path:[[0,0,0],[1,0,0]],profile:[[0,0],[1,0],[0,1]]},evaluate_mesh:{name:'A'},analyze_geometry:{name:'A'},boolean:{name:'A',operand_name:'B',new_name:'C',expected_revision:'a'.repeat(64),operand_revision:'b'.repeat(64),operation:'difference'}};
try{const list=await client.listTools();const SKILL_TOOLS=['blender_get_skill','blender_list_skills'];assert.equal(list.tools.length,TOOL_DEFINITIONS.length+SKILL_TOOLS.length);assert.deepEqual(list.tools.map(t=>t.name).sort(),[...operationNames.map(n=>'blender_'+n),...SKILL_TOOLS].sort());
for(const [op,args] of Object.entries(cases)){const r=await client.callTool({name:'blender_'+op,arguments:args});assert.equal(r.structuredContent?.ok,true,JSON.stringify(r));assert.equal(calls.at(-1).op,op);assert.equal(calls.at(-1).opts.readOnly,['evaluate_mesh','analyze_geometry'].includes(op));}
for(const [op,bad] of [['sweep_custom_profile',{caps:true,closed_profile:false}],['sweep_custom_profile',{profile:[[0,0],[0,0],[1,0]]}],['evaluate_mesh',{limit:4097}],['analyze_geometry',{evaluated:1}],['boolean',{operand_revision:'bad'}],['boolean',{new_name:'A'}]]){const n=calls.length;const r=await client.callTool({name:'blender_'+op,arguments:{...cases[op],...bad}});assert.equal(r.isError,true);assert.equal(calls.length,n);}
console.log('PASS: four 02b MCP routes, exact registry, six negative cases');}finally{await client.close();await server.close();}
