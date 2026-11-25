


import assert from 'node:assert/strict';
import { Buffer } from 'node:buffer';
import { createHash } from 'node:crypto';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { CallToolResultSchema } from '@modelcontextprotocol/sdk/types.js';

type Format = 'png' | 'jpeg';
function validate(reply: unknown, format: Format) {
  const r = CallToolResultSchema.parse(reply);
  assert(!r.isError, 'MCP reported isError');
  const s = r.structuredContent as {ok?: boolean; result?: {mime_type?: string; width?: number; height?: number; byte_size?: number}; request_id?: string} | undefined;
  assert(s?.ok === true && s.result, 'Missing successful structured result');
  const m = s.result;
  const images = r.content.filter(c => c.type === 'image');
  assert.equal(images.length, 1, 'Expected exactly one MCP image block');
  const img = images[0]!;
  assert(img.type === 'image');
  const mime = `image/${format}`;
  assert.equal(img.mimeType, mime, 'Image MIME mismatch');
  assert.equal(m.mime_type, mime, 'Metadata MIME mismatch');
  assert(img.data.length > 0 && /^[A-Za-z0-9+/]+={0,2}$/.test(img.data), 'Invalid base64');
  const bytes = Buffer.from(img.data, 'base64');
  assert.equal(bytes.toString('base64'), img.data, 'Noncanonical or corrupt base64');
  assert(bytes.length > 0, 'Empty image');
  assert.equal(bytes.length, m.byte_size, 'Byte count mismatch');
  assert.equal(m.width, 512); assert.equal(m.height, 512);
  if (format === 'png') {
    assert(bytes.length >= 45, 'PNG too short');
    assert.equal(bytes.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
    assert.equal(bytes.toString('ascii', 12, 16), 'IHDR');
    assert.equal(bytes.readUInt32BE(16), m.width); assert.equal(bytes.readUInt32BE(20), m.height);
    assert.equal(bytes.subarray(-12).toString('hex'), '0000000049454e44ae426082', 'Missing PNG IEND');
  } else {
    assert.equal(bytes.subarray(0, 3).toString('hex'), 'ffd8ff', 'Missing JPEG SOI');
    assert.equal(bytes.subarray(-2).toString('hex'), 'ffd9', 'Missing JPEG EOI');
  }
  return {bytes: bytes.length, mime, width:m.width, height:m.height, sha256:createHash('sha256').update(bytes).digest('hex'), request_id:s.request_id};
}
function counterprobes(reply: unknown, format: Format) {
  const r = CallToolResultSchema.parse(reply);
  assert.throws(() => validate({...r, content:r.content.filter(c=>c.type!=='image')},format), 'Missing image was accepted');
  assert.throws(() => validate({...r, content:r.content.map(c=>c.type==='image'?{...c,data:'!!!'}:c)},format), 'Bad base64 was accepted');
  assert.throws(() => validate({...r, content:r.content.map(c=>c.type==='image'?{...c,mimeType:'image/gif'}:c)},format), 'Bad MIME was accepted');
  assert.throws(() => validate({...r, structuredContent:{...r.structuredContent,result:{...(r.structuredContent?.result as object),byte_size:0}}},format), 'Bad size was accepted');
  console.log('PASS: 4 negative counterprobes');
}
async function main() {
  const url = process.env.MCP_URL ?? 'http://127.0.0.1:3000/mcp';
  const client = new Client({name:'blender-preview-diagnostic',version:'1.0.0'});
  const transport = new StreamableHTTPClientTransport(new URL(url));
  try {
    await client.connect(transport);
    for (const format of ['png','jpeg'] as const) {
      const reply = await client.request({method:'tools/call',params:{name:'blender_render_preview',arguments:{width:512,height:512,samples:16,format}}},CallToolResultSchema,{timeout:120000});
      console.log('Content types:',reply.content.map(c=>c.type).join(', '));
      console.log('PASS:',JSON.stringify(validate(reply,format)));
      counterprobes(reply,format);
    }
    console.log('PASS: local MCP image transport (PNG and JPEG)');
  } finally { await client.close(); }
}
main().catch((e:unknown)=>{console.error('FAIL:',e instanceof Error?e.message:String(e));process.exitCode=1;});
