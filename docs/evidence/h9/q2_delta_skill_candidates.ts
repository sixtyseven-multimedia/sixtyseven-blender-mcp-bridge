import { copyFileSync, cpSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { canonicalJson, hash, manifestSchema } from "../../../src/skill-package/format.js";
const [from,to,commit] = process.argv.slice(2);
if (!from || !to || !commit || !/^[a-f0-9]{40}$/.test(commit)) throw Error("Expected source, destination and local commit");
const names = ["material-artist-workflow", "pbr-material-science", "shader-graph-construction", "textures-uv-and-mapping"];
const changes: Record<string, Record<string, Array<[string,string]>>> = {
  "shader-graph-construction": {
    "references/tool-contract-notes.md": [
      ["`validate_only:true` runs the patch on a copy and returns issues without changing the scene.",
       "`validate_only: true` runs the patch on a disposable copy. It returns a simulated result or a validation error."],
      ["For zone assignment by face, the tag must already exist and you must pass `expected_tag_revision` with the mesh revision; read both first.",
       "Face assignment needs an existing FACE tag and all three revisions: `expected_slots_revision`, `expected_mesh_revision` and `expected_tag_revision`."],
    ],
    "references/groups-and-reuse.md": [
      ["Instantiation is idempotent for the same definition hash.",
       "Reuse requires `if_exists: \"reuse\"`, the same definition/parameter digest and the graph revision that was applied."],
    ],
  },
  "textures-uv-and-mapping": {
    "references/image-textures.md": [
      ["paths are relative; the file extension must match its content.",
       "paths are relative; the file extension must match its content. File import embeds a validated snapshot for safe reloading."],
    ],
  },
};
mkdirSync(to,{recursive:true});
for (const name of names) {
  const pkg=join(to,name);
  cpSync(join(from,name),pkg,{recursive:true});
  const manifest=join(pkg,"skill.manifest.json");
  const parsed=manifestSchema.parse(JSON.parse(readFileSync(manifest,"utf8")));
  for (const [file,edits] of Object.entries(changes[name]??{})) {
    const path=join(pkg,file);
    const entry=parsed.files.find(item=>item.path===file)!;
    let text=readFileSync(path,"utf8");
    for (const [old,replacement] of edits) {
      if (text.split(old).length!==2) throw Error(`Unexpected source at ${name}/${file}`);
      text=text.replace(old,replacement);
    }
    const updated=Buffer.from(text);
    writeFileSync(path,updated);
    entry.bytes=updated.length;
    entry.sha256=hash(updated);
  }
  writeFileSync(manifest,canonicalJson(manifestSchema.parse({...parsed,bridge_reference:commit})));
}
copyFileSync(join(from,"QUELLEN-UND-UNSICHERHEITEN.md"),join(to,"QUELLEN-UND-UNSICHERHEITEN.md"));
