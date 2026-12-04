import { buildSync } from "esbuild";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { bundleLicenses, readBundleLicenses } from "./preview-licenses.mjs";
const root = fileURLToPath(new URL("../", import.meta.url));
export function buildPreview() {
  const build = buildSync({absWorkingDir:root,entryPoints:["ui/preview/widget.ts"],bundle:true,format:"iife",platform:"browser",target:"es2022",minify:true,legalComments:"inline",write:false,metafile:true});
  const js=build.outputFiles[0].text.replace(/<\/script/gi,"<\\/script");
  if(js.includes("<!--")) throw new Error("Unsafe HTML embedding");
  const template=readFileSync(new URL("../ui/preview/template.html",import.meta.url),"utf8").replace(/\r\n/g,"\n");
  if(template.split("/*BUNDLE*/").length!==2) throw new Error("Invalid bundle placeholder");
  // Every delivered HTML copy carries the original notices as inert JSON too.
  const notices=JSON.stringify(readBundleLicenses(build.metafile)).replace(/</g,"\\u003c");
  return {html:template.replace("/*BUNDLE*/",()=>js).replace("</body>",()=>`<script type="application/json" id="third-party-notices">${notices}</script></body>`),metafile:build.metafile};
}
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const result=buildPreview();
  mkdirSync(new URL("../dist/ui/",import.meta.url),{recursive:true});
  writeFileSync(new URL("../dist/ui/preview.html",import.meta.url),result.html);
  writeFileSync(new URL("../dist/ui/metafile.json",import.meta.url),JSON.stringify(result.metafile,null,2)+"\n");
  bundleLicenses(result.metafile);
}
