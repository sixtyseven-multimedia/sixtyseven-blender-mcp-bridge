/** Assemble two private trial roots. Never writes the repository's normal skills or dist. */
import assert from "node:assert/strict";
import { copyFileSync, cpSync, existsSync, mkdirSync, readFileSync, symlinkSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { planSkillBuild } from "../../../../src/skill-package/build.js";
import { canonicalJson } from "../../../../src/skill-package/format.js";
import { PackageTree, readPackage } from "../../../../src/skill-package/package-tree.js";

const [requested, candidateSkills, seed, head] = process.argv.slice(2);
assert.ok(requested && candidateSkills && seed && /^[0-9a-f]{40}$/.test(head ?? ""));
const suite = resolve(requested!);
assert.ok(!existsSync(suite), "Specify a new private trial directory");
mkdirSync(suite);
const existing = JSON.parse(readFileSync("skills/approvals.json","utf8"));
const tools = JSON.parse(readFileSync("tests/reference/stdio-publication.json","utf8"));
const allowed = new Set<string>([...tools.tools.map((entry: {name:string}) => entry.name), "blender_show_preview"]);
const names = ["material-artist-workflow", "pbr-material-science", "shader-graph-construction", "textures-uv-and-mapping"];
const inputs = new PackageTree(candidateSkills!);

async function assemble(arm: "arm-a" | "arm-b") {
  const dst = join(suite,arm);
  mkdirSync(dst);
  const registry = join(dst,"test-registry");
  cpSync("skills",registry,{recursive:true});
  if (arm === "arm-b") {
    const approvals = [...existing.approvals];
    for (const name of names) {
      const pkg = readPackage(inputs,name);
      assert.equal(pkg.manifest.bridge_reference,head);
      cpSync(join(candidateSkills!,name),join(registry,name),{recursive:true});
      approvals.push({name,version:pkg.manifest.version,package_sha256:pkg.digest,
                      approved_by:"Isolated H9 A/B test approval only",approved_on:"2026-12-11"});
    }
    writeFileSync(join(registry,"approvals.json"),canonicalJson({approvals}));
  }
  cpSync("dist",join(dst,"dist"),{recursive:true,filter:path => !/[\\/]dist[\\/](skills|blender_chatgpt_bridge\.zip)(?:[\\/]|$)/.test(resolve(path))});
  copyFileSync("package.json",join(dst,"package.json"));
  copyFileSync(seed!,join(dst,"neutral-start.blend"));
  symlinkSync(resolve("node_modules"),join(dst,"node_modules"),process.platform === "win32" ? "junction" : "dir");
  const plan=planSkillBuild(registry,"0.1.0",head!,allowed);
  const distSkills=join(dst,"dist","skills");
  mkdirSync(distSkills,{recursive:true});
  for (const pkg of plan.checked) {
    for (const [file,body] of pkg.files) {
      const path=join(distSkills,pkg.manifest.name,file);
      mkdirSync(resolve(path,".."),{recursive:true});
      writeFileSync(path,body,{flag:"wx"});
    }
  }
  writeFileSync(join(distSkills,"index.json"),canonicalJson(plan.index),{flag:"wx"});
  const transport=new StdioClientTransport({command:process.execPath,args:[join(dst,"dist","stdio.js")],cwd:dst,
    env:{...Object.fromEntries(Object.entries(process.env).filter((entry):entry is [string,string]=>typeof entry[1]==="string" && !entry[0].startsWith("BLENDER_"))),
         BLENDER_BRIDGE_TOKEN:"a".repeat(48),BLENDER_BRIDGE_URL:"http://127.0.0.1:1",BLENDER_PREVIEW_UI:"on"}});
  const client=new Client({name:"h9-private-ab-smoke",version:"1.0.0"});
  try {
    await client.connect(transport);
    const catalog=await client.listTools();
    const inspected=await client.callTool({name:"blender_list_skills",arguments:{}});
    assert.equal(inspected.isError??false,false);
    return {catalog, skills:plan.index.packages,
            listing:inspected.structuredContent, scene:readFileSync(join(dst,"neutral-start.blend"))};
  } finally { await client.close(); }
}

const a=await assemble("arm-a");
const b=await assemble("arm-b");
assert.deepEqual(a.catalog,b.catalog);
assert.equal(a.catalog.tools.length,62);
assert.deepEqual(a.scene,b.scene);
assert.equal(a.skills.length,5);
assert.equal(b.skills.length,9);
assert.deepEqual(b.skills.filter(item=>!names.includes(item.name)),a.skills);
for (const [arm,trial] of [["arm-a",a],["arm-b",b]] as const) {
  const listing=(trial.listing as {result:{skills:{status:string}[]}}).result.skills;
  assert.equal(listing.length,trial.skills.length);
  assert.ok(listing.every(item=>item.status==="ready"),arm);
}
console.log(JSON.stringify({commit:head,tools:62,identical_catalog:true,identical_scene:true,
                             arm_a:5,arm_b:9,all_listed_ready:true},null,2));
