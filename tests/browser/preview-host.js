// Reduced prototype AppBridge host, run from a local file without network/CDP permissions.
import "../../ui/preview/ohne-eval.js";
import { AppBridge, PostMessageTransport } from "@modelcontextprotocol/ext-apps/app-bridge";

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const findings = [];
function check(value, name) { if (!value) throw new Error(name); }
async function wait(test) {
  for (let i=0;i<100;i++) { if(test()) return; await pause(20); }
  throw new Error("test setup/state timeout");
}
async function image(format="image/jpeg", color="black") {
  const canvas=document.createElement("canvas"); canvas.width=64; canvas.height=64;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = color;
  ctx.fillRect(0,0,64,64);
  const base64=canvas.toDataURL(format).split(",")[1];
  const bytes=Uint8Array.from(atob(base64),c=>c.charCodeAt(0));
  const sha256=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
  return {base64,mimeType:format,sha256,width:64,height:64};
}
async function mount(data, options={}) {
  const frame=document.createElement("iframe");
  frame.setAttribute("sandbox","allow-scripts allow-same-origin"); document.body.appendChild(frame);
  const setup=`window.__uploads=[];window.__states=[];window.__errors=[];window.__csp=[];
    window.addEventListener('error',()=>window.__errors.push('script_error'));
    document.addEventListener('securitypolicyviolation',()=>window.__csp.push('csp_error'));
    window.openai={widgetState:${JSON.stringify(options.saved??null)},
      async uploadFile(file){window.__uploads.push({size:file.size,type:file.type});${options.deferUpload?"await new Promise(resolve=>{window.__releaseUpload=resolve;window.__uploadWaiting=true;});window.__uploadReturned=true;":""}${options.uploadError?"throw new Error('PRIVATE_HOST_ERROR')":"return {fileId:'file_preview_test'}"}},
      setWidgetState(value){window.__states.push(structuredClone(value));${options.stateError?"if(value.imageIds.length)throw new Error('PRIVATE_HOST_ERROR');":""}this.widgetState=value;}};
    ${options.stateReadError?"Object.defineProperty(window.openai,'widgetState',{get(){throw new Error('PRIVATE_STATE_READ_ERROR');},set(){}});":""}
    ${options.deferLoad?`window.__hashDone=0;const digest=crypto.subtle.digest.bind(crypto.subtle);crypto.subtle.digest=async(...args)=>{const value=await digest(...args);window.__hashDone++;return value;};
      const preview=document.querySelector('#preview');Object.defineProperty(preview,'onload',{set(callback){preview.addEventListener('load',()=>{window.__loadWaiting=true;window.__releaseLoad=()=>callback(new Event('load'));},{once:true});}});`:""}
    ${options.missing?"delete window.openai.uploadFile;":""}
    ${options.clear!==false?"sessionStorage.clear();":""}`;
  const html=(options.html??window.__html).replace("<script>","<script>"+setup+"<"+"/script><script>");
  const csp="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'";
  const page=html.replace("<head>",`<head><meta http-equiv="Content-Security-Policy" content="${csp}">`);
  const bridge=new AppBridge(null,{name:"f1-local-host",version:"1"},{logging:{}},
    {hostContext:{theme:"light",displayMode:"inline",containerDimensions:{width:560,maxHeight:2000}}});
  let initialized=false;
  const deliver=(value)=>bridge.sendToolResult({content:[{type:"text",text:"Preview ready"}],_meta:{"blenderBridge/image":value,...(options.gallery?{"blenderBridge/gallery":options.gallery}:{}),...(options.autoShared?{"blenderBridge/sharedWithModel":true}:{})}});
  bridge.oninitialized=()=>{initialized=true;void bridge.sendToolInput({arguments:{}}).then(()=>deliver(data));};
  await bridge.connect(new PostMessageTransport(frame.contentWindow,frame.contentWindow));
  frame.srcdoc=page;
  await wait(()=>initialized && (options.deferLoad ? frame.contentWindow.__loadWaiting :
    ["ready","unavailable","invalid","pending","shared","unknown","auto_shared"].includes(frame.contentDocument.querySelector("#status")?.dataset.state)));
  const doc=frame.contentDocument, win=frame.contentWindow;
  return {frame,doc,win,deliver, state:()=>doc.querySelector("#status").dataset.state,
    click:()=>doc.querySelector("#share").click(),
    async close(){await bridge.close();frame.remove();}};
}
function sharedOracle(m) {
  check(m.state()==="shared","not shared");
  check(m.win.__uploads.length===1,"upload count");
  check(m.win.openai.widgetState.imageIds[0]==="file_preview_test","image attachment");
}
function pendingOracle(m,uploads=1) {
  check(m.state()==="pending","pending not shown");
  check(m.win.__uploads.length===uploads,"duplicate upload");
  check(!m.win.openai.widgetState.imageIds.length,"false success");
}
async function run(name,fn) { try {await fn();findings.push({name,ok:true});}catch(e){findings.push({name,ok:false,reason:e.message});} }
async function limitImage(format, side, targetBytes) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = side;
  canvas.getContext("2d").fillRect(0, 0, side, side);
  let bytes = Uint8Array.from(atob(canvas.toDataURL(format).split(",")[1]), character => character.charCodeAt(0));
  if (targetBytes !== undefined) {
    // Pad the JPEG with valid COM segments without changing the decoded image.
    const expanded = new Uint8Array(targetBytes);
    expanded.set(bytes.subarray(0, 2));
    const view = new DataView(expanded.buffer);
    let offset = 2;
    let remaining = targetBytes - bytes.length;
    while (remaining > 0) {
      let segment = Math.min(remaining, 65537);
      if (remaining > segment && remaining - segment < 4) segment -= 4;
      view.setUint16(offset, 0xfffe);
      view.setUint16(offset + 2, segment - 2);
      offset += segment;
      remaining -= segment;
    }
    expanded.set(bytes.subarray(2), offset);
    bytes = expanded;
  }
  const chunks = [];
  for (let i = 0; i < bytes.length; i += 32768) {
    chunks.push(String.fromCharCode(...bytes.subarray(i, i + 32768)));
  }
  const base64 = btoa(chunks.join(""));
  const sha256 = [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))]
    .map(byte => byte.toString(16).padStart(2, "0")).join("");
  return { base64, mimeType: format, sha256, width: side, height: side };
}

async function widgetLimits() {
  const budget = 256 * 1024;
  const jpeg = await limitImage("image/jpeg", 2048, budget);
  await run("accept 2048² JPEG at 256 KiB", async () => {
    const m = await mount(jpeg);
    try {
      check(m.state() === "ready" && m.win.__uploads.length === 0, "decode or pre-click state");
      check(m.doc.querySelector("#preview").naturalWidth === 2048, "width");
      m.click();
      await wait(() => m.state() === "shared");
      sharedOracle(m);
      check(m.win.__uploads[0].size === budget, "uploaded size");
    } finally { await m.close(); }
  });
  for (const [name, data] of [
    ["PNG", await image("image/png")],
    ["2049 px", { ...jpeg, width: 2049 }],
    ["base64 cap + 4", { ...jpeg, base64: jpeg.base64 + "AAAA" }],
    ["decoded cap + 1 within base64 cap", await limitImage("image/jpeg", 2048, budget + 1)]
  ]) await run(`reject ${name}`, async () => {
    const m = await mount(data);
    try {
      check(m.state() === "invalid" && m.doc.querySelector("#share").disabled, "guard failed");
      m.click();
      check(m.win.__uploads.length === 0, "unexpected upload");
    } finally { await m.close(); }
  });
}
async function main() {
try {
  await widgetLimits();
  if (!window.__limitsOnly) {
  const sample=await image(),jpeg=await image("image/jpeg", "white");
  for(const data of [sample,jpeg]) await run(`Q5 display/share ${data.mimeType}`,async()=>{
    const m=await mount(data);try{
      check(m.win.__uploads.length===0,"upload before click");
      check(m.doc.querySelector("#preview").naturalWidth===64,"display");
      m.click();m.click();await wait(()=>m.state()==="shared");sharedOracle(m);
      check(m.win.__errors.length===0 && m.win.__csp.length===0,"script/CSP error");
    }finally{await m.close();}
  });
  await run("Q5 two instances",async()=>{
    const a=await mount(sample),b=await mount(jpeg,{clear:false});try{
      a.click();await wait(()=>a.state()==="shared");check(b.state()==="ready" && b.win.__uploads.length===0,"instance isolation");
    }finally{await a.close();await b.close();}
  });
  await run("G1 gallery navigates recent renders and shares only this result",async()=>{
    const red=await image("image/jpeg","red"),blue=await image("image/jpeg","blue");
    const entry=(id,img,extra={})=>({id,created_at:"2026-12-16T21:00:00.000Z",mimeType:img.mimeType,sha256:img.sha256,width:64,height:64,base64:img.base64,...extra});
    const tampered={...entry("0000000d",blue),sha256:"0".repeat(64)};
    const gallery={name:"recent",current:"0000000c",entries:[entry("0000000a",red,{slot:"before",label:"Before"}),tampered,entry("0000000b",blue),
      {id:"0000000c",created_at:"2026-12-16T21:00:00.000Z",mimeType:jpeg.mimeType,sha256:jpeg.sha256,width:64,height:64}]};
    const m=await mount(jpeg,{gallery});try{
      await wait(()=>!m.doc.querySelector("#gallery").hidden);
      const thumbs=m.doc.querySelectorAll("#strip button");
      check(thumbs.length===3,"tampered entry not skipped");
      check(m.doc.querySelector("#position").textContent.startsWith("3 / 3 · this result"),"current not selected");
      check(m.doc.querySelector("#next").disabled && !m.doc.querySelector("#share").disabled,"initial controls");
      thumbs[0].click();
      check(m.doc.querySelector("#preview").src.endsWith(red.base64),"first entry not shown");
      check(m.doc.querySelector("#position").textContent.includes("Before") && m.doc.querySelector("#share").disabled,"earlier entry shareable");
      m.click();await pause(50);check(m.win.__uploads.length===0,"upload of earlier entry");
      m.doc.dispatchEvent(new m.win.KeyboardEvent("keydown",{key:"ArrowRight"}));
      check(m.doc.querySelector("#position").textContent.startsWith("2 / 3"),"keyboard navigation");
      m.doc.querySelector("#next").click();
      check(m.doc.querySelector("#preview").src.endsWith(jpeg.base64),"back to own image");
      m.click();await wait(()=>m.state()==="shared");sharedOracle(m);
      check(m.win.__errors.length===0 && m.win.__csp.length===0,"script/CSP error");
    }finally{await m.close();}
  });
  await run("G3 shared result needs no click",async()=>{
    const m=await mount(jpeg,{autoShared:true});try{
      check(m.state()==="auto_shared" && m.doc.querySelector("#share").hidden,"share button still offered");
      check(m.doc.querySelector("#explain").textContent.includes("returned to the model"),"explanation not adapted");
      m.click();await pause(50);check(m.win.__uploads.length===0 && m.win.__states.length===0,"upload despite shared result");
    }finally{await m.close();}
  });
  await run("G2 single render shows no gallery",async()=>{
    const m=await mount(jpeg,{gallery:{name:"recent",current:"0000000c",entries:[{id:"0000000c",mimeType:jpeg.mimeType,sha256:jpeg.sha256,width:64,height:64}]}});
    try{check(m.doc.querySelector("#gallery").hidden && m.state()==="ready","gallery for one render");}finally{await m.close();}
  });
  await run("Q5 missing function",async()=>{const m=await mount(sample,{missing:true});try{check(m.state()==="unavailable" && m.doc.querySelector("#share").disabled,"missing function");}finally{await m.close();}});
  await run("Q5 upload failure",async()=>{const m=await mount(sample,{uploadError:true});try{m.click();await wait(()=>m.state()==="upload_failed");check(m.win.__uploads.length===1,"automatic retry");check(!m.doc.body.innerText.includes("PRIVATE_HOST_ERROR"),"raw host error leaked");}finally{await m.close();}});
  await run("Q6 partial share/reload/retry same ID",async()=>{
    const a=await mount(sample,{stateError:true});let stored;try{
      a.click();await wait(()=>a.state()==="pending");pendingOracle(a);stored=structuredClone(a.win.openai.widgetState);
      a.click();await pause(100);pendingOracle(a);
    }finally{await a.close();}
    const b=await mount(sample,{saved:stored,stateError:true,clear:false});try{
      pendingOracle(b,0);b.click();await pause(100);pendingOracle(b,0);
    }finally{await b.close();}
  });
  await run("Q7 mismatch blocks share",async()=>{const m=await mount({...sample,sha256:"0".repeat(64)});try{check(m.state()==="invalid" && m.doc.querySelector("#share").disabled,"hash gate");m.click();await pause(50);check(m.win.__uploads.length===0,"hash upload");}finally{await m.close();}});
  await run("B2 conflict during initial load stays locked",async()=>{
    const m=await mount(sample,{deferLoad:true});try{
      await m.deliver(jpeg);await wait(()=>m.state()==="invalid");
      m.win.openai.widgetState={privateContent:{hash:sample.sha256,fileId:"file_previous",status:"pending"},imageIds:[]};
      m.win.dispatchEvent(new m.win.Event("openai:set_globals"));
      m.win.__releaseLoad();await wait(()=>m.win.__hashDone>0);await pause(0);
      m.win.dispatchEvent(new m.win.Event("openai:set_globals"));m.click();
      check(m.state()==="invalid" && m.doc.querySelector("#share").disabled,"load/restore lifted conflict");
      check(m.win.__uploads.length===0 && m.win.__states.length===0,"transfer after load conflict");
    }finally{await m.close();}
  });
  await run("B2 conflict during upload never attaches image",async()=>{
    const m=await mount(sample,{deferUpload:true});try{
      m.click();await wait(()=>m.win.__uploadWaiting);
      await m.deliver(jpeg);await wait(()=>m.state()==="invalid");
      m.win.__releaseUpload();await wait(()=>m.win.__uploadReturned);await pause(0);
      m.win.dispatchEvent(new m.win.Event("openai:set_globals"));m.click();
      check(m.state()==="invalid" && m.doc.querySelector("#share").disabled,"upload/restore lifted conflict");
      check(m.win.__uploads.length===1,"second upload after conflict");
      check(m.win.__states.every(s=>s.imageIds.length===0),"model attachment after conflict");
    }finally{await m.close();}
  });
  await run("B3 malformed/unreadable saved state warns without upload",async()=>{
    const fresh=await mount(sample);try{check(fresh.state()==="ready" && fresh.win.__uploads.length===0,"fresh state not ready");}finally{await fresh.close();}
    const broken=[
      {saved:{privateContent:{hash:sample.sha256,status:"pending"}}},
      {saved:{privateContent:{hash:sample.sha256,fileId:17,status:"pending"}}},
      {saved:{privateContent:{hash:sample.sha256,fileId:" ",status:"pending"}}},
      {saved:{privateContent:{fileId:"file_previous",status:"pending"}}},
      {saved:{privateContent:{hash:jpeg.sha256,fileId:"file_previous",status:"pending"}}},
      {saved:{privateContent:[]}}, {saved:{privateContent:"broken"}}, {stateReadError:true}
    ];
    for(const options of broken){const m=await mount(sample,options);try{
      check(m.state()==="unknown" && m.doc.querySelector("#status").innerText.includes("may duplicate"),"missing uncertain-state warning");
      check(m.win.__uploads.length===0 && m.win.__states.length===0,"automatic upload/attachment from stored state");
      check(m.win.__errors.length===0,"uncaught state read error");
    }finally{await m.close();}}
  });
  // Two focused negative controls, not a mutation series.
  await run("Q6 criterion detects false success",async()=>{
    const m=await mount(sample,{stateError:true,html:window.__falseSuccess});try{
      m.click();await pause(200);let rejected=false;try{pendingOracle(m);}catch{rejected=true;}check(rejected,"criterion ineffective");
    }finally{await m.close();}
  });
  await run("Q7 criterion detects removed hash gate",async()=>{
    const m=await mount({...sample,sha256:"0".repeat(64)},{html:window.__noHash});try{
      let rejected=false;try{check(m.state()==="invalid" && m.doc.querySelector("#share").disabled,"hash gate");}catch{rejected=true;}check(rejected,"criterion ineffective");
    }finally{await m.close();}
  });
  }
} catch(e) {findings.push({name:"browser setup",ok:false,reason:e.message});}
document.querySelector("#results").textContent=JSON.stringify(findings);
document.body.dataset.complete="true";
}
void main();
