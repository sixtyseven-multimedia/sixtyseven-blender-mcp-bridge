import { readFileSync, mkdirSync, copyFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
const root=fileURLToPath(new URL("../",import.meta.url));
export function readBundleLicenses(metafile) {
  const inventory=JSON.parse(readFileSync(join(root,"ui/preview/components.json"),"utf8"));
  const actual=[...new Set(Object.keys(metafile.inputs).filter(p=>p.includes("node_modules/")).map(p=>{
    const name=p.split("node_modules/").at(-1);return name.split("/").slice(0,name.startsWith("@")?2:1).join("/");
  }))].sort();
  if(JSON.stringify(actual)!==JSON.stringify(inventory.map(x=>x.name).sort()))throw new Error("Bundled component inventory differs; review required");
  for(const component of inventory) {
    const installed=JSON.parse(readFileSync(join(root,"node_modules",component.name,"package.json"),"utf8"));
    if(installed.version!==component.version)throw new Error("Bundled component version differs");
  }
  return inventory.map(component=>({...component,text:readFileSync(join(root,"ui/preview/licenses",component.file),"utf8")}));
}
export function bundleLicenses(metafile) {
  const inventory=readBundleLicenses(metafile);
  const dir=join(root,"dist/ui/licenses");mkdirSync(dir,{recursive:true});
  for(const component of inventory)copyFileSync(join(root,"ui/preview/licenses",component.file),join(dir,component.file));
  const notice="Blender Preview UI – bundled third-party components\n\n"+inventory.map(c=>`${c.name} ${c.version}\n${c.source}\n${c.license}\nLicense text: licenses/${c.file}\n`).join("\n")+
    "\nThe ext-apps original license contains its MIT/Apache-2.0 transition notice and both license texts. These notices do not constitute a legal determination of individual contributions.\n";
  writeFileSync(join(root,"dist/ui/THIRD_PARTY_NOTICES.txt"),notice);
  copyFileSync(join(root,"ui/preview/components.json"),join(root,"dist/ui/components.json"));
}
