import assert from 'node:assert/strict';
import {McpServer} from '@modelcontextprotocol/sdk/server/mcp.js';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {InMemoryTransport} from '@modelcontextprotocol/sdk/inMemory.js';
import {registerTools, TOOL_DEFINITIONS} from '../dist/tools/register-tools.js';
const calls=[];
const bridge={call:async(op,args,opts)=>{calls.push({op,args,opts});return {result:op==='render_preview'?{image_base64:'YWJj',mime_type:'image/jpeg'}:{name:'test'},warnings:[],requestId:'test'};}};
const server=new McpServer({name:'test',version:'1.0.0'});registerTools(server,bridge,{commandTimeoutMs:1000,renderTimeoutMs:1000});
const client=new Client({name:'client',version:'1.0.0'});const [a,b]=InMemoryTransport.createLinkedPair();await server.connect(a);await client.connect(b);
try {
 const listed=await client.listTools();const SKILL_TOOLS=['blender_get_skill','blender_list_skills'];assert.equal(listed.tools.length,TOOL_DEFINITIONS.length+SKILL_TOOLS.length);assert.equal(new Set(listed.tools.map(t=>t.name)).size,listed.tools.length);
 const def={kind:'bezier',points:[{co:[0,0,0]},{co:[0,0,1]}]};const base={name:'Path',new_name:'New',expected_revision:'a'.repeat(64)};const rows=[[[0,0,0],[1,0,0]],[[0,0,1],[1,0,1]]];
 const cases={create_curve:{name:'Path',...def},get_curve:{name:'Path'},edit_curve:{...base,...def},sweep_profile:{...base,radius:.1},loft_profiles:{name:'Loft',profiles:rows},convert_to_mesh:base};
 for(const [op,args] of Object.entries(cases)){const r=await client.callTool({name:'blender_'+op,arguments:args});assert.equal(r.structuredContent?.ok,true,JSON.stringify(r));assert.equal(calls.at(-1).op,op);assert.equal(calls.at(-1).opts.readOnly,op==='get_curve');}
 for(const [op,extra] of [['create_curve',{kind:'bad'}],['create_curve',{cyclic:true}],['create_curve',{points:[{co:[0,0,0]},{co:[0,0,0]}]}],['create_curve',{resolution:33}],['create_curve',{name:'ä'.repeat(32)}],['edit_curve',{expected_revision:'bad'}],['edit_curve',{new_name:'Path'}],['sweep_profile',{radius:0}],['loft_profiles',{profiles:[rows[0],[...rows[1],[2,0,1]]]}],['convert_to_mesh',{code:'bad'}]]){let n=calls.length;const r=await client.callTool({name:'blender_'+op,arguments:{...cases[op],...extra}});assert.equal(r.isError,true);assert.equal(calls.length,n);}
 const p=await client.callTool({name:'blender_render_preview',arguments:{width:128,height:128}});assert.equal(p.structuredContent.result.image_base64,'YWJj');assert.equal(p.content.find(c=>c.type==='image').data,'YWJj');
 console.log('PASS: SDK discovery of every registered tool, six routes, ten negative cases, both preview channels');
}finally{await client.close();await server.close();}
