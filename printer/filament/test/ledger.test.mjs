import { describe, it, expect, beforeEach } from "vitest";
import { mkdtempSync, writeFileSync, appendFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { ledgerDir, readEvents, appendEvent, nextTrackId } from "../src/ledger.mjs";

let dir;
beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), "ledger-"));
});

describe("readEvents", () => {
  it("skips a half-written last line with a warning and keeps the rest", () => {
    const lines = [
      { type: "track", at: "2026-11-22T10:00:00Z", trackId: "fil-0001", shelfId: "a" },
      { type: "load", at: "2026-11-22T10:01:00Z", trackId: "fil-0001", slot: "A1" },
      { type: "note", at: "2026-11-22T10:02:00Z", text: "hi" },
    ].map((e) => JSON.stringify(e));
    writeFileSync(join(dir, "events.jsonl"), lines.join("\n") + '\n{"type":"print","at":"2026-11');
    const { events, warnings } = readEvents(dir);
    expect(events).toHaveLength(3);
    expect(warnings).toHaveLength(1);
    expect(warnings[0]).toMatch(/line 4/);
  });

  it("returns nothing for a missing ledger", () => {
    expect(readEvents(join(dir, "nope"))).toEqual({ events: [], warnings: [] });
  });
});

describe("appendEvent", () => {
  it("round-trips through readEvents and stamps a time", () => {
    const saved = appendEvent(dir, { type: "note", text: "first" });
    expect(saved.at).toMatch(/^\d{4}-\d\d-\d\dT/);
    const { events } = readEvents(dir);
    expect(events).toEqual([saved]);
  });

  it("refuses an event that carries the printer access code", () => {
    const env = { BAMBU_TOKEN: "12345678" };
    expect(() => appendEvent(dir, { type: "note", BAMBU_TOKEN: "x" }, env)).toThrow(/access code/);
    expect(() => appendEvent(dir, { type: "note", text: "code 12345678 here" }, env)).toThrow(/access code/);
  });

  it("refuses an unknown event type", () => {
    expect(() => appendEvent(dir, { type: "explode" })).toThrow(/unknown event type/);
  });
});

describe("nextTrackId", () => {
  it("counts up from the highest id", () => {
    const events = [
      { type: "track", trackId: "fil-0007" },
      { type: "track", trackId: "fil-0002" },
    ];
    expect(nextTrackId(events)).toBe("fil-0008");
    expect(nextTrackId([])).toBe("fil-0001");
  });
});

describe("ledgerDir", () => {
  it("defaults to the main clone's printer/levels", () => {
    expect(ledgerDir({ HOME: "/Users/x" })).toBe("/Users/x/ClaudeCode Projects/3D Printing/printer/levels");
  });
  it("honours FILAMENT_LEDGER", () => {
    expect(ledgerDir({ FILAMENT_LEDGER: "/x" })).toBe("/x");
  });
});
