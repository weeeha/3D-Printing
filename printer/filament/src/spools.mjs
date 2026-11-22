/** The shelf: every spool bought, as built by catalog/scripts/build-spools.mjs. */
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
export const SHELF_PATH = resolve(here, "../../../catalog/src/data/spools.json");

export function loadShelf(path = SHELF_PATH) {
  if (!existsSync(path)) {
    throw new Error(`no shelf at ${path}: run "npm run data" in catalog/ first`);
  }
  return JSON.parse(readFileSync(path, "utf8"));
}
