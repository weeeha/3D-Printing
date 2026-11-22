/**
 * Fold the ledger into grams left per tracked spool. Pure: no disk, no clock.
 *
 * A spool's level is a base minus the prints charged to it since that base.
 * The base resets on a weigh-in (counted), a guess or an RFID reading
 * (estimated), and on empty (0, counted). An RFID reading never replaces a
 * weigh-in, which is the more precise of the two.
 */

export const LOW_GRAMS = 200;

/** The TRONXY glow set is one shelf entry for four 250 g spools; it is tracked as one of them. */
const QUARTER_KG_BUNDLE = /glow-in-the-dark-bundle/;

export function statedNetGrams(spool) {
  if (QUARTER_KG_BUNDLE.test(spool.id ?? "")) return 250;
  return Math.round((spool.weightKg ?? 1) * 1000);
}

const round1 = (g) => Math.round(g * 10) / 10;

/** Prints sort by when they started: that is when the slot's spool was feeding. */
const sortKey = (e) => (e.type === "print" ? e.started ?? e.at : e.at) ?? "";

function inTimeOrder(events) {
  return events
    .map((e, i) => ({ e, i }))
    .sort((a, b) => {
      const ka = sortKey(a.e);
      const kb = sortKey(b.e);
      return ka < kb ? -1 : ka > kb ? 1 : a.i - b.i;
    })
    .map(({ e }) => e);
}

function reset(t, grams, kind) {
  t.base = grams;
  t.baseKind = kind;
  t.charged = 0;
  t.sincePrints = 0;
  t.partialPrint = false;
}

/** `recentSince` (ISO time) adds `recentGrams`: grams printed from each spool since then. */
export function computeLevels(events, spools, options = {}) {
  return foldLedger(events, spools, options).levels;
}

/** Levels, plus the print grams that landed on a slot with no spool assigned. */
export function foldLedger(events, spools, { recentSince = null } = {}) {
  const uncharged = [];
  const shelf = new Map(spools.map((s) => [s.id, s]));
  const tracks = new Map();
  const slots = new Map();

  const occupy = (trackId, slot) => {
    const t = tracks.get(trackId);
    if (t.slot) slots.delete(t.slot);
    const previous = slots.get(slot);
    if (previous && previous !== trackId) tracks.get(previous).slot = null;
    slots.set(slot, trackId);
    t.slot = slot;
  };

  const vacate = (slot) => {
    const trackId = slots.get(slot);
    if (trackId) tracks.get(trackId).slot = null;
    slots.delete(slot);
  };

  for (const e of inTimeOrder(events)) {
    const t = tracks.get(e.trackId);
    switch (e.type) {
      case "track": {
        const spool = shelf.get(e.shelfId) ?? null;
        const stated = spool ? statedNetGrams(spool) : 1000;
        const unknown = e.start === "unknown";
        tracks.set(e.trackId, {
          trackId: e.trackId, shelfId: e.shelfId, spool, stated,
          trayUuid: e.trayUuid ?? null, slot: null, lastWeighed: null, startGrams: null,
          base: unknown ? null : stated, baseKind: unknown ? "unknown" : "stated",
          charged: 0, sincePrints: 0, partialPrint: false, tareEstimated: false, recentGrams: 0,
        });
        break;
      }
      case "load":
        if (t) occupy(e.trackId, e.slot);
        break;
      case "unload":
        vacate(e.slot);
        break;
      case "weigh":
        if (t) {
          reset(t, e.gross - (e.tare ?? 0), "weigh");
          t.tareEstimated = Boolean(e.tareEstimated);
          t.lastWeighed = e.at;
        }
        break;
      case "guess":
        if (t) reset(t, e.grams, "guess");
        break;
      case "rfid": {
        let owner = [...tracks.values()].find((x) => x.trayUuid && x.trayUuid === e.trayUuid);
        if (!owner && e.trayUuid) {
          const occupant = tracks.get(slots.get(e.slot));
          if (occupant && !occupant.trayUuid) {
            occupant.trayUuid = e.trayUuid;
            owner = occupant;
          }
        }
        if (!owner) break;
        if (owner.slot !== e.slot) occupy(owner.trackId, e.slot);
        if (typeof e.remain === "number" && e.remain >= 0 && owner.baseKind !== "weigh") {
          reset(owner, (owner.stated * e.remain) / 100, "rfid");
        }
        break;
      }
      case "print": {
        const share = e.outcome === "finished" ? 1 : (e.progress ?? 100) / 100;
        for (const [slot, grams] of Object.entries(e.grams ?? {})) {
          const owner = tracks.get(slots.get(slot));
          if (!owner) {
            uncharged.push({ slot, grams: round1(grams * share), started: e.started ?? e.at, at: e.at });
            continue;
          }
          owner.charged += grams * share;
          owner.sincePrints += 1;
          if (recentSince && sortKey(e) >= recentSince) owner.recentGrams += grams * share;
          if (share < 1) owner.partialPrint = true;
        }
        break;
      }
      case "empty": {
        const owner = tracks.get(slots.get(e.slot));
        if (!owner) break;
        if (owner.base === null) owner.startGrams = round1(owner.charged);
        reset(owner, 0, "empty");
        vacate(e.slot);
        break;
      }
    }
  }

  const levels = [...tracks.values()].map((t) => {
    const grams = t.base === null ? null : round1(Math.max(0, t.base - t.charged));
    const exact = (t.baseKind === "weigh" || t.baseKind === "empty") && !t.partialPrint && !t.tareEstimated;
    return {
      trackId: t.trackId,
      shelfId: t.shelfId,
      line: t.spool?.productLine ?? null,
      colour: t.spool?.colourName ?? null,
      material: t.spool?.material ?? null,
      hex: t.spool?.hex ?? null,
      rfid: Boolean(t.trayUuid),
      grams,
      confidence: grams === null ? "unknown" : exact ? "counted" : "estimated",
      slot: t.slot,
      lastWeighed: t.lastWeighed,
      sincePrints: t.sincePrints,
      startGrams: t.startGrams,
      recentGrams: round1(t.recentGrams),
    };
  });
  return { levels, uncharged };
}

/** Shelf spools nobody has opened yet, as a count per product line and colour. */
export function unopenedCounts(events, spools) {
  const tracked = new Set(events.filter((e) => e.type === "track").map((e) => e.shelfId));
  const groups = new Map();
  for (const s of spools) {
    if (tracked.has(s.id)) continue;
    const key = `${s.material}|${s.productLine}|${s.colourName}`;
    const g = groups.get(key) ?? {
      line: s.productLine, colour: s.colourName, material: s.material, hex: s.hex,
      gramsEach: statedNetGrams(s), count: 0,
    };
    g.count += 1;
    groups.set(key, g);
  }
  return [...groups.values()];
}
