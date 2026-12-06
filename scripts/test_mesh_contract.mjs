// Cross-platform test of compiled schemas and actual MCP SDK discovery/routing.
// Does NOT simulate or claim Blender geometry validation.
import assert from 'node:assert/strict';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {PassThrough} from 'node:stream';
import {StdioServerTransport} from '@modelcontextprotocol/sdk/server/stdio.js';
import {MAX_INPUT_BYTES} from '../dist/stdio-server.js';
import {createMcpServer} from '../dist/mcp-server.js';
import {loadConfig} from '../dist/config.js';
import {createMeshSchema, getMeshSchema, editMeshSchema, setShadingSchema} from '../dist/bridge/mesh-schemas.js';
import {TOOL_DEFINITIONS} from '../dist/tools/register-tools.js';
const base = {name:'Cube',new_name:'Variant',expected_revision:'a'.repeat(64)};
const mesh = {name:'Triangle',vertices:[[0,0,0],[1,0,0],[0,1,0]],faces:[[0,1,2]]};
const edit = {...base,operation:'bevel',selection:{mode:'all'},offset:0.1};
assert(createMeshSchema.safeParse(mesh).success);
assert(getMeshSchema.safeParse({name:'Cube'}).success);
assert(editMeshSchema.safeParse(edit).success);
assert(setShadingSchema.safeParse({...base,mode:'smooth'}).success);
for (const bad of [{faces:[[0,1,3]]},{faces:[[0,1,1]]},{faces:[[0,1,2],[2,1,0]]},{edges:[[0,1],[1,0]]},{vertices:[[NaN,0,0]]},{vertices:[[true,0,0]]},{name:'ä'.repeat(32)},{code:'unsafe'}]) assert(!createMeshSchema.safeParse({...mesh,...bad}).success,JSON.stringify(bad));
for (const bad of [{new_name:'Cube'},{expected_revision:'stale'},{selection:{mode:'indices',indices:[1,1]}},{selection:{mode:'indices',indices:[]}},{selection:{mode:'all',indices:[0]}},{offset:0},{segments:5},{cuts:1},{operation:'execute_python'}]) assert(!editMeshSchema.safeParse({...edit,...bad}).success,JSON.stringify(bad));
assert(!getMeshSchema.safeParse({name:'Cube',limit:513}).success);
assert(!setShadingSchema.safeParse({...base,mode:'auto'}).success);
console.log('PASS: schema positives and 19 negative counterprobes');
const original = ['get_status','get_scene_summary','get_object','create_primitive','duplicate_object','rename_object','set_transform','set_visibility','create_or_update_material','assign_material','create_light','update_light','create_or_update_camera','set_world','add_modifier','remove_modifier','delete_objects','render_preview','save_copy'];
const expected = [...original,'get_mesh','create_mesh','edit_mesh','set_shading','create_curve','get_curve','edit_curve','sweep_profile','loft_profiles','convert_to_mesh','sweep_custom_profile','evaluate_mesh','analyze_geometry','boolean','list_materials','get_material','get_material_graph','list_shader_capabilities','get_shader_capabilities'].map(v=>'blender_'+v).sort();
assert.deepEqual(TOOL_DEFINITIONS.map(t=>t.name).sort(),expected);
const shaderSocket = {
  identifier: 'Roughness',
  name: 'Roughness',
  direction: 'INPUT',
  socket_type: 'VALUE',
  socket_class: 'NodeSocketFloatFactor',
  rna_type: 'FLOAT',
  value_type: 'FLOAT',
  value: 0.5,
  readable: true,
  constraints: {
    hard_min: 0, hard_max: 1,
    soft_min: 0, soft_max: 1,
    array_length: 0
  },
  enabled: true,
  unavailable: false,
  linked: false,
  rna_readonly: false,
  write_supported: true,
  write_eligible: true,
  blocked_reason: null
};

const shaderResult = {
  material_name: 'Material',
  node_name: 'Shader',
  node_type: 'ShaderNodeBsdfPrincipled',
  material_editable: true,
  tree_editable: true,
  total: 1,
  offset: 0,
  next_offset: null,
  items: [shaderSocket]
};

let shaderResponse = shaderResult;
const calls=[];
const mock = {call:async (op,args,opts)=>{calls.push({op,args,opts});return {requestId:'test',warnings:[],result:op==='get_shader_capabilities'?shaderResponse:op==='render_preview'?{image_base64:'YWJj',mime_type:'image/jpeg'}:{operation:op}};}};
const mcp = createMcpServer(mock,loadConfig({BLENDER_BRIDGE_TOKEN:'test-token'}));
const client = new Client({name:'mesh-contract-test',version:'0.1.0'});
const input = new PassThrough();
const output = new PassThrough();
const server = mcp.prepareStdio(input, output, MAX_INPUT_BYTES);
try {
  await server.connect();
  await client.connect(new StdioServerTransport(output, input, {maxBufferSize: MAX_INPUT_BYTES}));
  const list=await client.listTools(); assert.deepEqual(list.tools.map(t=>t.name).sort(),expected);
  for (const [name,args,readonly] of [['get_mesh',{name:'Cube'},true],['create_mesh',mesh,false],['edit_mesh',edit,false],['set_shading',{...base,mode:'smooth'},false]]) {
    const r=await client.callTool({name:'blender_'+name,arguments:args});
    assert.equal(r.structuredContent?.ok,true,JSON.stringify(r)); assert.equal(calls.at(-1).op,name); assert.equal(calls.at(-1).opts.readOnly,readonly);
  }
  const shaderArgs = {
    name: 'blender_get_shader_capabilities',
    arguments: {
      material_name: 'Material',
      node_name: 'Shader'
    }
  };

  const positive = await client.callTool(shaderArgs);

  assert.equal(positive.isError, undefined);
  assert.equal(positive.structuredContent?.ok, true);
  assert.deepEqual(
    positive.structuredContent?.result,
    shaderResult
  );
  assert.equal(calls.at(-1).op, 'get_shader_capabilities');
  assert.equal(calls.at(-1).opts.readOnly, true);

  console.log('PASS: valid shader output through actual MCP SDK');

  for (const [label, response] of [
    [
      'structural contradiction',
      {
        ...shaderResult,
        items: [{ ...shaderSocket, direction: 'SIDEWAYS' }]
      }
    ],
    [
      'semantic socket contradiction',
      {
        ...shaderResult,
        items: [{ ...shaderSocket, write_supported: false }]
      }
    ],
    [
      'semantic material contradiction',
      {
        ...shaderResult,
        material_editable: false
      }
    ]
  ]) {
    shaderResponse = response;
    const before = calls.length;
    const rejected = await client.callTool(shaderArgs);

    assert.equal(calls.length, before + 1);
    assert.equal(rejected.isError, true, label);
    assert.notEqual(rejected.structuredContent?.ok, true, label);

    console.log('PASS: MCP rejects ' + label);
  }

  shaderResponse = shaderResult;

  const restored = await client.callTool(shaderArgs);
  assert.equal(restored.structuredContent?.ok, true);
  assert.deepEqual(restored.structuredContent?.result, shaderResult);

  console.log('PASS: valid shader output restored');

  const count=calls.length;
  const fail=await client.callTool({name:'blender_edit_mesh',arguments:{...edit,offset:0}});
  assert.equal(fail.isError,true); assert.equal(calls.length,count,'invalid request reached bridge');
  const preview=await client.callTool({name:'blender_render_preview',arguments:{width:128,height:128}});
  assert.equal(preview.structuredContent?.result?.image_base64,'YWJj','existing experimental image path lost');
  assert.equal(preview.content.find(c=>c.type==='image')?.data,'YWJj','standard image block lost');
  console.log('PASS: actual SDK lists 38 tools, routes 4 new tools, rejects invalid request before bridge, preserves both preview channels (mock data only)');
} finally { await client.close(); await server.close(); }
