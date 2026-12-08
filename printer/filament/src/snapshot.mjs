/** levels.json: what the catalog reads. Written after every change to the ledger. */
import { mkdirSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { LOW_GRAMS } from "./levels.mjs";

export function writeSnapshot(dir, levels, unopened, generatedAt = new Date().toISOString()) {
  mkdirSync(dir, { recursive: true });
  const tmp = join(dir, "levels.json.tmp");
  writeFileSync(tmp, JSON.stringify({ generatedAt, lowGrams: LOW_GRAMS, levels, unopened }, null, 2));
  renameSync(tmp, join(dir, "levels.json"));
}
