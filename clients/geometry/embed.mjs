// Writes shapes.embedded.js: the geometry library as one plain script without imports or exports,
// for agents that can run JavaScript but cannot load local files. Defines the object `shapes`.
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

export function embedded() {
  const source = readFileSync(new URL("shapes.mjs", import.meta.url), "utf8");
  if (/^\s*import\b/m.test(source)) throw new Error("shapes.mjs must stay free of imports");
  const names = [...source.matchAll(/^export (?:const|function|class) (\w+)/gm)].map(m => m[1]);
  return `// Generated from shapes.mjs by embed.mjs. Do not edit.\nconst shapes = (() => {\n${source.replace(/^export /gm, "")}\nreturn { ${names.join(", ")} };\n})();\n`;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) writeFileSync(new URL("shapes.embedded.js", import.meta.url), embedded());
