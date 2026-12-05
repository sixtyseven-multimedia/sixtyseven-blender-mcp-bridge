import fs from "node:fs";
import { syncBuiltinESMExports } from "node:module";

const readFileSync = fs.readFileSync;
fs.readFileSync = (path, ...args) => {
  if (path instanceof URL && path.pathname.endsWith("/dist/ui/preview.html")) {
    throw Object.assign(new Error("Fixture simulates an absent preview bundle."), { code: "ENOENT" });
  }
  return readFileSync(path, ...args);
};
syncBuiltinESMExports();
