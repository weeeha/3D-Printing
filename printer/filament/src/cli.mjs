/**
 * `levels`: read and change the filament ledger. Pure enough to test: it takes
 * the ledger folder, the shelf and the time, and returns text and an exit code.
 */
import { readFileSync } from "node:fs";
import { unzipSync, strFromU8 } from "fflate";
import { parseSliceInfo } from "../../../catalog/scripts/slice-lib.mjs";
import { appendEvent, nextTrackId, readEvents } from "./ledger.mjs";
import { computeLevels, unopenedCounts, statedNetGrams, LOW_GRAMS } from "./levels.mjs";
import { need } from "./need.mjs";
import { findGaps } from "./gaps.mjs";
import { writeSnapshot } from "./snapshot.mjs";

export const USAGE = `usage: levels <command>
  show                                  every tracked spool: slot, grams, confidence
  load <spool> <slot>                   say which spool is in A1..B4 or ext
  unload <slot>
  weigh <spool> <gross g> [--tare g]    a kitchen-scale reading
  guess <spool> <quarter|half|three-quarters|full|grams>
  empty <slot>                          the spool in that slot ran out
  need <file.3mf>                       is there enough for this sliced model?
  reorder                               spools under ${LOW_GRAMS} g and colours with no sealed spare
  log-print <file.3mf> --slots 1=A1,2=B4 [--progress N]   a print the watcher missed
  gaps                                  what the ledger could not count
  ams [--json]                          what the printer's AMS reports loaded now (type, colour, remain)
<spool> is a track id (fil-0001) or a shelf id from catalog/src/data/spools.json.`;

const SLOT = /^(?:[AB][1-4]|ext)$/;
const FRACTIONS = { quarter: 0.25, half: 0.5, "three-quarters": 0.75, full: 1 };
/** Empty-spool weights until Nick measures one: Bambu's reusable plastic spool, a typical third-party spool. */
export const STATED_TARE = { bambu: 250, amazon: 200 };
const MUTATING = new Set(["load", "unload", "weigh", "guess", "empty", "log-print"]);

class UsageError extends Error {}
const fail = (msg) => {
  throw new UsageError(msg);
};

const fmtGrams = (g) => (g === null ? "?" : `${Math.round(g * 10) / 10} g`);
const name = (x) => `${x.line} ${x.colour}`;

function flag(args, key) {
  const i = args.indexOf(key);
  if (i === -1) return null;
  const value = args[i + 1];
  args.splice(i, 2);
  return value;
}

function sliceFilaments(path) {
  const zip = unzipSync(new Uint8Array(readFileSync(path)));
  const xml = zip["Metadata/slice_info.config"];
  if (!xml) fail(`${path} is not sliced: no Metadata/slice_info.config inside`);
  return parseSliceInfo(strFromU8(xml)).filaments;
}

export function run(argv, { dir, spools, now = new Date().toISOString(), env = process.env }) {
  const args = argv.filter(Boolean);
  const [command, ...rest] = args;
  const { events, warnings } = readEvents(dir);
  const shelf = new Map(spools.map((s) => [s.id, s]));
  const out = [...warnings.map((w) => `warning: ${w}`)];
  const write = (event) => {
    const saved = appendEvent(dir, { at: now, ...event }, env);
    events.push(saved);
    return saved;
  };
  const levelsNow = () => computeLevels(events, spools);

  /** A track id, or a shelf id (tracked on first use; an opened spool of the same kind is reused for load). */
  const resolve = (ref, { start = "stated", reuseOpened = false } = {}) => {
    if (!ref) fail("missing <spool>");
    if (/^fil-\d+$/.test(ref)) {
      if (!events.some((e) => e.type === "track" && e.trackId === ref)) fail(`no tracked spool ${ref}`);
      return ref;
    }
    const spool = shelf.get(ref) ?? fail(`no spool ${ref} on the shelf`);
    const existing = events.find((e) => e.type === "track" && e.shelfId === ref);
    if (existing) return existing.trackId;
    if (reuseOpened) {
      const opened = levelsNow().find((l) =>
        l.slot === null && l.grams !== 0 && l.material === spool.material
        && l.line === spool.productLine && l.colour === spool.colourName);
      if (opened) return opened.trackId;
    }
    return write({ type: "track", trackId: nextTrackId(events), shelfId: ref, start }).trackId;
  };
  const slotArg = (s) => (SLOT.test(s ?? "") ? s : fail(`not a slot: ${s} (use A1..A4, B1..B4 or ext)`));

  try {
    switch (command) {
      case "show": {
        for (const l of levelsNow()) {
          out.push([l.trackId, (l.slot ?? "-").padEnd(3), name(l).padEnd(28), fmtGrams(l.grams).padStart(9),
            l.confidence.padEnd(9), l.rfid ? "rfid" : ""].join("  ").trimEnd());
        }
        if (out.length === warnings.length) out.push("nothing tracked yet: start with `levels load <spool> <slot>`");
        break;
      }
      case "load": {
        const slot = slotArg(rest[1]);
        const trackId = resolve(rest[0], { reuseOpened: true });
        write({ type: "load", trackId, slot });
        out.push(`${trackId} loaded in ${slot}`);
        break;
      }
      case "unload":
        write({ type: "unload", slot: slotArg(rest[0]) });
        out.push(`${rest[0]} is empty`);
        break;
      case "weigh": {
        const tare = flag(rest, "--tare");
        const gross = Number(rest[1]);
        if (!Number.isFinite(gross)) fail("weigh needs the gross weight in grams");
        const trackId = resolve(rest[0]);
        const shelfId = events.find((e) => e.type === "track" && e.trackId === trackId).shelfId;
        const source = shelf.get(shelfId)?.source ?? "amazon";
        write({ type: "weigh", trackId, gross, tare: tare === null ? STATED_TARE[source] : Number(tare), tareEstimated: tare === null });
        out.push(`${trackId} weighed`);
        break;
      }
      case "guess": {
        const trackId = resolve(rest[0], { start: "unknown" });
        const shelfId = events.find((e) => e.type === "track" && e.trackId === trackId).shelfId;
        const stated = shelf.has(shelfId) ? statedNetGrams(shelf.get(shelfId)) : 1000;
        const grams = rest[1] in FRACTIONS ? FRACTIONS[rest[1]] * stated : Number(rest[1]);
        if (!Number.isFinite(grams)) fail("guess takes quarter, half, three-quarters, full or grams");
        write({ type: "guess", trackId, grams });
        out.push(`${trackId} set to about ${fmtGrams(grams)}`);
        break;
      }
      case "empty":
        write({ type: "empty", slot: slotArg(rest[0]) });
        out.push(`the spool in ${rest[0]} is used up`);
        break;
      case "need": {
        const rows = need(sliceFilaments(rest[0] ?? fail("need takes a sliced .3mf")), levelsNow(), unopenedCounts(events, spools));
        for (const r of rows) {
          const where = r.from === "unopened" ? `unopened ${name(r.spool)}`
            : r.spool ? `${r.spool.trackId} (${r.spool.slot ?? "-"})` : "";
          const note = r.verdict === "short" ? `short by ${r.shortBy} g` : r.verdict;
          out.push([`${r.filament.type} ${r.filament.hex}`.padEnd(14), fmtGrams(r.grams).padStart(9),
            note.padEnd(16), where, r.match === "close" ? "(close colour)" : ""].join("  ").trimEnd());
        }
        break;
      }
      case "reorder": {
        const since = new Date(Date.parse(now) - 60 * 86400e3).toISOString();
        const levels = computeLevels(events, spools, { recentSince: since });
        const sealed = unopenedCounts(events, spools);
        const low = levels.filter((l) => l.grams !== null && l.grams < LOW_GRAMS)
          .sort((a, b) => a.grams - b.grams || b.recentGrams - a.recentGrams);
        for (const l of low) out.push(`low: ${name(l).padEnd(28)} ${fmtGrams(l.grams).padStart(9)}  ${l.trackId} ${l.slot ?? "-"}`);
        const seen = new Set();
        for (const l of levels) {
          const key = `${l.material}|${l.line}|${l.colour}`;
          if (seen.has(key)) continue;
          seen.add(key);
          const spare = sealed.find((u) => `${u.material}|${u.line}|${u.colour}` === key);
          if (!spare) out.push(`no sealed spool left: ${name(l)}`);
        }
        if (out.length === warnings.length) out.push("nothing to reorder");
        break;
      }
      case "log-print": {
        const slots = flag(rest, "--slots") ?? fail("log-print needs --slots 1=A1,2=B4");
        const progress = Number(flag(rest, "--progress") ?? 100);
        const filaments = sliceFilaments(rest[0] ?? fail("log-print takes a sliced .3mf"));
        const map = Object.fromEntries(slots.split(",").map((p) => p.split("=")));
        const grams = {};
        for (const f of filaments) {
          const slot = slotArg(map[String(f.slot)] ?? fail(`--slots has no AMS slot for filament ${f.slot}`));
          grams[slot] = Math.round(((grams[slot] ?? 0) + f.grams) * 10) / 10;
        }
        write({ type: "print", started: now, outcome: progress >= 100 ? "finished" : "cancelled", progress, grams, countedBy: "manual" });
        out.push(`logged ${Object.values(grams).reduce((a, b) => a + b, 0).toFixed(1)} g`);
        break;
      }
      case "gaps": {
        const gaps = findGaps(events);
        for (const g of gaps) {
          out.push([g.kind.padEnd(15), (g.slot ?? "").padEnd(4), g.from, g.to ? `to ${g.to}` : "", g.detail].join("  "));
        }
        if (gaps.length === 0) out.push("nothing missed");
        break;
      }
      default:
        return { stdout: USAGE, code: 2 };
    }
  } catch (err) {
    if (err instanceof UsageError) return { stdout: `${err.message}\n\n${USAGE}`, code: 2 };
    throw err;
  }

  if (MUTATING.has(command)) writeSnapshot(dir, computeLevels(events, spools), unopenedCounts(events, spools), now);
  return { stdout: out.join("\n"), code: 0 };
}
