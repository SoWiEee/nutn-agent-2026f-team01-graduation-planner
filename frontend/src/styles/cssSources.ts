/// <reference types="node" />
import { readdirSync, readFileSync } from "node:fs";

// Vitest hands `?raw` CSS imports back empty, so stylesheets are read from disk.
const dir = new URL("./", import.meta.url);
export const stylesheets: [string, string][] = readdirSync(dir)
  .filter((name) => name.endsWith(".css"))
  .map((name) => [`./${name}`, readFileSync(new URL(name, dir), "utf8")]);
