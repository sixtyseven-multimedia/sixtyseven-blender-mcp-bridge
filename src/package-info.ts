import { readFileSync } from "node:fs";
import { z } from "zod";

const packageSchema = z.object({
  version: z.string()
});

/** Liest die Paketdaten relativ zum Programm, nie aus dem Arbeitsverzeichnis (KF2). */
export const getPackageVersion = (): string => {
  try {
    const packageJson = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8")) as unknown;
    return packageSchema.parse(packageJson).version;
  } catch {
    return "0.0.0";
  }
};
