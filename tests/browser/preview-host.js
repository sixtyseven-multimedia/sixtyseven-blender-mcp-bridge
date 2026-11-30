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
async function image(format="image/png") {
  const canvas=document.createElement("canvas"); canvas.width=64; canvas.height=64;
  canvas.getContext("2d").fillRect(0,0,64,64);
  const base64=canvas.toDataURL(format).split(",")[1];
  const bytes=Uint8Array.from(atob(base64),c=>c.charCodeAt(0));
  const sha256=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
  return {base64,mimeType:format,sha256,width:64,height:64};
}
async function mount(data, options={}) {
  const frame=document.createElement("iframe");
  frame.setAttribute("sandbox","allow-scripts allow-same-origin"); document.body.appendChild(frame);
  const setup=`window.__uploads=[];window.__errors=[];window.__csp=[];
    window.addEventListener('error',()=>window.__errors.push('script_error'));
    document.addEventListener('securitypolicyviolation',()=>window.__csp.push('csp_error'));
    window.openai={widgetState:${JSON.stringify(options.saved??null)},
      async uploadFile(file){window.__uploads.push({size:file.size,type:file.type});${options.uploadError?"throw new Error('PRIVATE_HOST_ERROR')":"return {fileId:'file_preview_test'}"}},
      setWidgetState(value){${options.stateError?"if(value.imageIds.length)throw new Error('PRIVATE_HOST_ERROR');":""}this.widgetState=value;}};
    ${options.missing?"delete window.openai.uploadFile;":""}
    ${options.clear!==false?"sessionStorage.clear();":""}`;
  const html=(options.html??window.__html).replace("<script>","<script>"+setup+"<"+"/script><script>");
  const csp="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'";
  const page=html.replace("<head>",`<head><meta http-equiv="Content-Security-Policy" content="${csp}">`);
  const bridge=new AppBridge(null,{name:"f1-local-host",version:"1"},{logging:{}},
    {hostContext:{theme:"light",displayMode:"inline",containerDimensions:{width:560,maxHeight:2000}}});
  let initialized=false;
  bridge.oninitialized=()=>{initialized=true;void bridge.sendToolInput({arguments:{}}).then(()=>bridge.sendToolResult({content:[{type:"text",text:"Preview ready"}],_meta:{"blenderBridge/image":data}}));};
  await bridge.connect(new PostMessageTransport(frame.contentWindow,frame.contentWindow));
  frame.srcdoc=page;
  await wait(()=>initialized && ["ready","unavailable","invalid","pending","shared","unknown"].includes(frame.contentDocument.querySelector("#status")?.dataset.state));
  const doc=frame.contentDocument, win=frame.contentWindow;
  return {frame,doc,win, state:()=>doc.querySelector("#status").dataset.state,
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
async function main() {
try {
  const png=await image(),jpeg=await image("image/jpeg");
  for(const data of [png,jpeg]) await run(`Q5 display/share ${data.mimeType}`,async()=>{
    const m=await mount(data);try{
      check(m.win.__uploads.length===0,"upload before click");
      check(m.doc.querySelector("#preview").naturalWidth===64,"display");
      m.click();m.click();await wait(()=>m.state()==="shared");sharedOracle(m);
      check(m.win.__errors.length===0 && m.win.__csp.length===0,"script/CSP error");
    }finally{await m.close();}
  });
  await run("Q5 two instances",async()=>{
    const a=await mount(png),b=await mount(jpeg,{clear:false});try{
      a.click();await wait(()=>a.state()==="shared");check(b.state()==="ready" && b.win.__uploads.length===0,"instance isolation");
    }finally{await a.close();await b.close();}
  });
  await run("Q5 missing function",async()=>{const m=await mount(png,{missing:true});try{check(m.state()==="unavailable" && m.doc.querySelector("#share").disabled,"missing function");}finally{await m.close();}});
  await run("Q5 upload failure",async()=>{const m=await mount(png,{uploadError:true});try{m.click();await wait(()=>m.state()==="upload_failed");check(m.win.__uploads.length===1,"automatic retry");check(!m.doc.body.innerText.includes("PRIVATE_HOST_ERROR"),"raw host error leaked");}finally{await m.close();}});
  await run("Q6 partial share/reload/retry same ID",async()=>{
    const a=await mount(png,{stateError:true});let stored;try{
      a.click();await wait(()=>a.state()==="pending");pendingOracle(a);stored=structuredClone(a.win.openai.widgetState);
      a.click();await pause(100);pendingOracle(a);
    }finally{await a.close();}
    const b=await mount(png,{saved:stored,stateError:true,clear:false});try{
      pendingOracle(b,0);b.click();await pause(100);pendingOracle(b,0);
    }finally{await b.close();}
  });
  await run("Q7 mismatch blocks share",async()=>{const m=await mount({...png,sha256:"0".repeat(64)});try{check(m.state()==="invalid" && m.doc.querySelector("#share").disabled,"hash gate");m.click();await pause(50);check(m.win.__uploads.length===0,"hash upload");}finally{await m.close();}});
  // Two focused negative controls, not a mutation series.
  await run("Q6 criterion detects false success",async()=>{
    const m=await mount(png,{stateError:true,html:window.__falseSuccess});try{
      m.click();await pause(200);let rejected=false;try{pendingOracle(m);}catch{rejected=true;}check(rejected,"criterion ineffective");
    }finally{await m.close();}
  });
  await run("Q7 criterion detects removed hash gate",async()=>{
    const m=await mount({...png,sha256:"0".repeat(64)},{html:window.__noHash});try{
      let rejected=false;try{check(m.state()==="invalid" && m.doc.querySelector("#share").disabled,"hash gate");}catch{rejected=true;}check(rejected,"criterion ineffective");
    }finally{await m.close();}
  });
} catch(e) {findings.push({name:"browser setup",ok:false,reason:e.message});}
document.querySelector("#results").textContent=JSON.stringify(findings);
document.body.dataset.complete="true";
}
void main();
