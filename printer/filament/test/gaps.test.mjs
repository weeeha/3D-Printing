import { describe, it, expect } from "vitest";
import { findGaps } from "../src/gaps.mjs";
import { run } from "../src/cli.mjs";
import { appendEvent } from "../src/ledger.mjs";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const t = (h, m = 0) => new Date(Date.UTC(2026, 10, 22, h, m)).toISOString();

describe("findGaps", () => {
  it("reports the time the watcher was down", () => {
    const gaps = findGaps([
      { type: "watch", state: "down", at: t(10) },
      { type: "watch", state: "up", at: t(14) },
    ]);
    expect(gaps).toEqual([expect.objectContaining({ kind: "watcher-down", from: t(10), to: t(14) })]);
  });

  it("reports a watcher that came up without having said it went down", () => {
    const gaps = findGaps([
      { type: "watch", state: "up", at: t(8) },
      { type: "note", text: "x", at: t(9) },
      { type: "watch", state: "up", at: t(12) },
    ]);
    expect(gaps).toEqual([expect.objectContaining({ kind: "watcher-down", from: t(9), to: t(12) })]);
  });

  it("reports an RFID drop that no counted print explains", () => {
    const gaps = findGaps([
      { type: "rfid", slot: "A2", trayUuid: "U", remain: 80, at: t(9) },
      { type: "rfid", slot: "A2", trayUuid: "U", remain: 50, at: t(15) },
    ]);
    expect(gaps).toEqual([expect.objectContaining({ kind: "rfid-drop", slot: "A2", from: t(9), to: t(15) })]);
  });

  it("does not report an RFID drop covered by a print on that slot", () => {
    const gaps = findGaps([
      { type: "track", trackId: "fil-0001", shelfId: "x", trayUuid: "U", at: t(8) },
      { type: "load", trackId: "fil-0001", slot: "A2", at: t(8) },
      { type: "rfid", slot: "A2", trayUuid: "U", remain: 80, at: t(9) },
      { type: "print", started: t(10), at: t(12), outcome: "finished", grams: { A2: 290 } },
      { type: "rfid", slot: "A2", trayUuid: "U", remain: 50, at: t(15) },
    ]);
    expect(gaps).toEqual([]);
  });

  it("reports a slot that changed with no load after it", () => {
    const gaps = findGaps([
      { type: "note", kind: "slot-changed", slot: "A3", at: t(9) },
    ]);
    expect(gaps).toEqual([expect.objectContaining({ kind: "slot-changed", slot: "A3" })]);
    expect(findGaps([
      { type: "note", kind: "slot-changed", slot: "A3", at: t(9) },
      { type: "track", trackId: "fil-0001", shelfId: "x", at: t(10) },
      { type: "load", trackId: "fil-0001", slot: "A3", at: t(10) },
    ])).toEqual([]);
  });

  it("reports a print on a slot with no spool assigned", () => {
    const gaps = findGaps([
      { type: "print", started: t(10), at: t(11), outcome: "finished", grams: { ext: 50 } },
    ]);
    expect(gaps).toEqual([expect.objectContaining({ kind: "uncharged-print", slot: "ext" })]);
  });
});

describe("levels gaps", () => {
  it("prints the gaps, or says there are none", () => {
    const dir = mkdtempSync(join(tmpdir(), "gaps-"));
    expect(run(["gaps"], { dir, spools: [], env: {} }).stdout).toMatch(/nothing missed/);
    appendEvent(dir, { type: "print", started: t(10), at: t(11), outcome: "finished", grams: { ext: 50 } }, {});
    const r = run(["gaps"], { dir, spools: [], env: {} });
    expect(r.code).toBe(0);
    expect(r.stdout).toMatch(/uncharged-print\s+ext/);
  });
});
