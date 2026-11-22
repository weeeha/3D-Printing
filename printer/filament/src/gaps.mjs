/**
 * What the ledger cannot vouch for. A P1 printer keeps no job history over
 * MQTT, so gaps come from the ledger's own signals: watcher downtime, slots
 * that changed with no load, RFID drops no counted print explains, and print
 * grams that landed on a slot with no spool assigned.
 */
import { foldLedger } from "./levels.mjs";

/** An RFID reading this many points lower, with no print on the slot in between, is a gap. */
export const RFID_DROP_POINTS = 5;

export function findGaps(events) {
  const ordered = [...events].sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : 0));
  const prints = ordered.filter((e) => e.type === "print");
  const gaps = [];

  let downAt = null;
  let seenUp = false;
  let lastAt = null;
  const lastRfid = new Map();
  const changedSlots = new Map();

  for (const e of ordered) {
    if (e.type === "watch") {
      if (e.state === "down") downAt = e.at;
      if (e.state === "up") {
        if (downAt) gaps.push({ kind: "watcher-down", from: downAt, to: e.at, detail: "the watcher was stopped" });
        else if (seenUp && lastAt) gaps.push({ kind: "watcher-down", from: lastAt, to: e.at, detail: "the watcher restarted without a clean stop" });
        downAt = null;
        seenUp = true;
      }
    }
    if (e.type === "rfid" && e.trayUuid && typeof e.remain === "number" && e.remain >= 0) {
      const prev = lastRfid.get(e.trayUuid);
      if (prev && prev.remain - e.remain >= RFID_DROP_POINTS) {
        const covered = prints.some((p) => p.at > prev.at && (p.started ?? p.at) < e.at
          && (p.grams?.[e.slot] !== undefined || p.grams?.[prev.slot] !== undefined));
        if (!covered) {
          gaps.push({ kind: "rfid-drop", slot: e.slot, from: prev.at, to: e.at,
            detail: `the printer reports ${prev.remain - e.remain}% used with no print counted` });
        }
      }
      lastRfid.set(e.trayUuid, e);
    }
    if (e.type === "note" && e.kind === "slot-changed") changedSlots.set(e.slot, e.at);
    if (e.type === "load") changedSlots.delete(e.slot);
    lastAt = e.at;
  }

  for (const [slot, at] of changedSlots) {
    gaps.push({ kind: "slot-changed", slot, from: at, detail: "a different spool is in this slot: say which with levels load" });
  }
  for (const u of foldLedger(events, []).uncharged) {
    gaps.push({ kind: "uncharged-print", slot: u.slot, from: u.started, to: u.at, detail: `${u.grams} g printed with no spool assigned` });
  }
  return gaps;
}
