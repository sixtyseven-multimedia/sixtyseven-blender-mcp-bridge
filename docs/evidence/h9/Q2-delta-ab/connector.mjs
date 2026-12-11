/** Test-only STDIO connector. Each connection owns a separate factory Blender and saved scene. */
import { spawn } from "node:child_process";
import { once } from "node:events";
import { copyFile, mkdir, mkdtemp, readFile, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const [rootArg, armName, blenderArg, sourceArg] = process.argv.slice(2);
if (!rootArg || !["arm-a", "arm-b"].includes(armName) || !blenderArg || !sourceArg) {
  throw new Error("Usage: node connector.mjs <trial-root> <arm-a|arm-b> <blender.exe> <H9-source>");
}
const root = resolve(rootArg);
const arm = join(root,armName);
const runs = join(root,"runs");
await mkdir(runs,{recursive:true});
const run = await mkdtemp(join(runs,armName+"-"));
const project = join(run,armName);
await mkdir(project);
await mkdir(join(project,"delivery"));
const profiles = join(run,"factory-profile");
await mkdir(profiles);
const start = join(project,"neutral-start.blend");
await copyFile(join(arm,"neutral-start.blend"),start);
const worktree = resolve(sourceArg);
const launcher = join(worktree,"blender_tests","h9_q2_ab_bridge.py");
const blender = spawn(resolve(blenderArg),["--background","--factory-startup","--disable-autoexec",start,
  "--python-exit-code","99","--python",launcher,"--",project],{
    cwd:worktree,windowsHide:true,stdio:["ignore","ignore","inherit"],
    env:{...process.env,BLENDER_USER_RESOURCES:profiles}
  });
let failure;
let runtime;
blender.once("error",error=>{failure=error});
const stop = join(project,"stop.request");
async function finish() {
  await writeFile(stop,"", {flag:"a"});
  for(let i=0;i<100 && blender.exitCode===null && !failure;i++) await delay(50);
  if(blender.exitCode===null && !failure) blender.kill();
}
try {
  const session = join(project,"local-session.json");
  const deadline = Date.now()+25000;
  while (!runtime && Date.now()<deadline && blender.exitCode===null && !failure) {
    try { runtime=JSON.parse(await readFile(session,"utf8")); }
    catch(error) { if(error.code!=="ENOENT" && !(error instanceof SyntaxError)) throw error; }
    if(!runtime) await delay(100);
  }
  if(!runtime) throw failure ?? Error("Isolated Blender did not publish a test session");
  const url = new URL(runtime.BLENDER_BRIDGE_URL);
  if(url.hostname!=="127.0.0.1" || !url.port || url.port==="8765") throw Error("Unexpected bridge endpoint");
  const env = {...Object.fromEntries(Object.entries(process.env).filter(([key])=>!key.startsWith("BLENDER_"))),...runtime};
  const blocklist = await readFile(join(arm,"skill-blocklist.txt"),"utf8").catch(error=>{
    if(error.code==="ENOENT") return "";
    throw error;
  });
  if(blocklist.trim())env.BLENDER_SKILLS_BLOCKLIST=blocklist.trim();
  const child = spawn(process.execPath,[join(arm,"dist","stdio.js")],{cwd:arm,windowsHide:true,stdio:"inherit",env});
  const stopChild=()=>child.kill();
  process.once("SIGINT",stopChild);
  process.once("SIGTERM",stopChild);
  try {
    const [exit] = await once(child,"exit");
    process.exitCode = exit ?? 1;
  } finally {
    process.off("SIGTERM",stopChild);
    process.off("SIGINT",stopChild);
  }
} finally {
  await finish();
}
