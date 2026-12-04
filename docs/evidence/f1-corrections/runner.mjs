import { spawnSync, execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { resolve } from "node:path";
const root=process.cwd(), out=resolve(root,"docs/evidence/f1-corrections");
mkdirSync(out,{recursive:true});
const git=(...args)=>execFileSync("git",args,{encoding:"utf8"}).trim();
const commit=git("rev-parse","HEAD");
const assertFrozen=()=>{
  if(git("rev-parse","HEAD")!==commit || git("status","--porcelain","--untracked-files=no"))throw new Error("Tracked test inputs changed");
};
assertFrozen();
const env={...process.env,TEMP:resolve(root,".tmp"),TMP:resolve(root,".tmp"),NODE_COMPILE_CACHE:resolve(root,".tmp/node-compile-cache"),
  PATH:"F:\\laragon\\bin\\nodejs\\node-v26;"+process.env.PATH,npm_config_cache:resolve(root,".npm-cache"),npm_config_offline:"true"};
const npm="F:/laragon/bin/nodejs/node-v26/node_modules/npm/bin/npm-cli.js";
const commands=[
  ["build",[npm,"run","build"]],
  ["lint",[npm,"run","lint"]],
  ["typecheck",[npm,"run","typecheck"]],
  ["focused",["node_modules/vitest/vitest.mjs","run","tests/unit/preview-contract.test.ts","tests/integration/preview-ui.test.ts","--configLoader","native","--reporter=json","--outputFile=docs/evidence/f1-corrections/focused-tests.json"]],
  ["browser",["tests/browser/preview.mjs"]]
];
const evidence={testedCommit:commit,startedAtUtc:new Date().toISOString(),node:process.version,results:[]};
for(const [name,args] of commands){
  assertFrozen();
  const r=spawnSync(process.execPath,args,{env,cwd:root,encoding:"utf8",windowsHide:true,maxBuffer:16*1024*1024});
  const stdout=r.stdout??"",stderr=r.stderr??"";
  writeFileSync(resolve(out,name+".txt"),`Tested commit: ${commit}\nCommand: ${JSON.stringify([process.execPath,...args])}\nExit: ${r.status}\n\n${stdout}${stderr}`);
  evidence.results.push({name,exit:r.status,error:r.error?.message??null});
  if(name==="focused" && !r.error){const path=resolve(out,"focused-tests.json"),report=JSON.parse(readFileSync(path,"utf8"));report.testedCommit=commit;writeFileSync(path,JSON.stringify(report,null,2)+"\n");}
  if(name==="browser" && !r.error && stdout.trim()){const report=JSON.parse(stdout);writeFileSync(resolve(out,"browser.json"),JSON.stringify(report,null,2)+"\n");}
  assertFrozen();
  writeFileSync(resolve(out,"run.json"),JSON.stringify(evidence,null,2)+"\n");
  console.log(name+": "+r.status);
  if(r.status!==0){process.exitCode=1;break;}
}
evidence.completedAtUtc=new Date().toISOString();
evidence.uiSha256=createHash("sha256").update(readFileSync("dist/ui/preview.html")).digest("hex");
evidence.protectedDiff=git("diff","9a3861c41663cb71bbea5750d956559a251dcc40..HEAD","--name-only","--","package.json","package-lock.json","blender_addon","src/bridge/client.ts","src/tools/common.ts","src/tools/render-core.ts","tests/fixtures/preview/off.json");
writeFileSync(resolve(out,"run.json"),JSON.stringify(evidence,null,2)+"\n");
