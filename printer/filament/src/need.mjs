/**
 * "Is there enough for this print?" per filament of a sliced model.
 * The slicer gives only material and colour, so "exact" means a colour within
 * EXACT_DE of the spool's; within CLOSE_DE it is a close match, which is never
 * reported as enough. Material must match exactly.
 */
import { deltaE } from "./oklab.mjs";

export const EXACT_DE = 2;
export const CLOSE_DE = 8;

const sameMaterial = (a, b) => (a ?? "").toUpperCase() === (b ?? "").toUpperCase();
const round1 = (g) => Math.round(g * 10) / 10;

function candidates(filament, levels, unopened) {
  const out = [];
  const consider = (spool, grams, loaded, from) => {
    if (!sameMaterial(spool.material, filament.type)) return;
    if (!filament.hex) {
      out.push({ spool, grams, loaded, from, match: "any" });
      return;
    }
    if (!spool.hex) return;
    const d = deltaE(filament.hex, spool.hex);
    if (d >= CLOSE_DE) return;
    out.push({ spool, grams, loaded, from, match: d < EXACT_DE ? "exact" : "close" });
  };
  for (const l of levels) consider(l, l.grams, Boolean(l.slot), l.slot ? "loaded" : "tracked");
  for (const u of unopened) if (u.count > 0) consider(u, u.gramsEach, false, "unopened");
  return out;
}

/** "any" is a filament the file gave no colour, so any spool of the material will do. */
const certain = (c) => c.match === "exact" || c.match === "any";
const enough = (c, grams) => certain(c) && c.grams !== null && c.grams >= grams;

/** Best first: certain colour, has enough, loaded, most grams. */
function rank(list, grams) {
  const key = (c) => [certain(c) ? 0 : 1, enough(c, grams) ? 0 : 1, c.loaded ? 0 : 1, -(c.grams ?? -1)];
  return [...list].sort((a, b) => {
    const ka = key(a);
    const kb = key(b);
    for (let i = 0; i < ka.length; i++) if (ka[i] !== kb[i]) return ka[i] - kb[i];
    return 0;
  });
}

export function need(filaments, levels, unopened = []) {
  return filaments.map((filament) => {
    const best = rank(candidates(filament, levels, unopened), filament.grams)[0];
    if (!best) {
      return { filament, grams: filament.grams, match: "none", spool: null, from: null, verdict: "no-match", shortBy: null };
    }
    let verdict = "unknown";
    let shortBy = null;
    if (certain(best) && best.grams !== null) {
      verdict = best.grams >= filament.grams ? "enough" : "short";
      if (verdict === "short") shortBy = round1(filament.grams - best.grams);
    }
    return { filament, grams: filament.grams, match: best.match, spool: best.spool, from: best.from, verdict, shortBy };
  });
}
