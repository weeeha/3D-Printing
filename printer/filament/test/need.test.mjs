import { describe, it, expect } from "vitest";
import { deltaE } from "../src/oklab.mjs";
import { need, CLOSE_DE } from "../src/need.mjs";

const level = (over) => ({
  trackId: "fil-0001", material: "PLA", hex: "#FFFFFF", grams: 900,
  confidence: "estimated", slot: "B4", ...over,
});
const white250 = [{ slot: 1, type: "PLA", hex: "#FFFFFF", grams: 250 }];

describe("deltaE", () => {
  it("is 0 for the same colour and large for black vs white", () => {
    expect(deltaE("#FFFFFF", "#FFFFFF")).toBe(0);
    expect(deltaE("#000000", "#FFFFFF")).toBeGreaterThan(90);
  });
  it("treats an off-white as close but not exact", () => {
    const d = deltaE("#FFFFFF", "#F2EEE6");
    expect(d).toBeGreaterThan(2);
    expect(d).toBeLessThan(CLOSE_DE);
  });
});

describe("need", () => {
  it("says enough when a loaded spool of the same material and colour has the grams", () => {
    const [row] = need(white250, [level({})]);
    expect(row).toMatchObject({ grams: 250, match: "exact", verdict: "enough", shortBy: null });
    expect(row.spool.trackId).toBe("fil-0001");
  });

  it("never lets PETG stand in for PLA", () => {
    const [row] = need(white250, [level({ material: "PETG" })]);
    expect(row).toMatchObject({ match: "none", verdict: "no-match", spool: null });
  });

  it("calls a close colour close, and never enough", () => {
    const [row] = need(white250, [level({ hex: "#F2EEE6", grams: 1000 })]);
    expect(row).toMatchObject({ match: "close", verdict: "unknown" });
  });

  it("says short by the difference", () => {
    const [row] = need(white250, [level({ grams: 80 })]);
    expect(row).toMatchObject({ verdict: "short", shortBy: 170 });
  });

  it("says unknown when the matching spool's level is unknown", () => {
    const [row] = need(white250, [level({ grams: null, confidence: "unknown" })]);
    expect(row.verdict).toBe("unknown");
  });

  it("prefers a loaded spool over an unloaded one with more grams", () => {
    const rows = need(white250, [
      level({ trackId: "fil-0002", slot: null, grams: 1000 }),
      level({ trackId: "fil-0001", slot: "B4", grams: 900 }),
    ]);
    expect(rows[0].spool.trackId).toBe("fil-0001");
  });

  it("prefers a spool that has enough over a loaded one that is short", () => {
    const rows = need(white250, [
      level({ trackId: "fil-0001", slot: "A2", grams: 80 }),
      level({ trackId: "fil-0002", slot: "B4", grams: 900 }),
    ]);
    expect(rows[0]).toMatchObject({ verdict: "enough" });
    expect(rows[0].spool.trackId).toBe("fil-0002");
  });

  it("matches a filament with no colour to any spool of that material", () => {
    const [row] = need([{ slot: 1, type: "PLA", hex: null, grams: 35 }], [
      level({ material: "PETG", grams: 900 }),
      level({ trackId: "fil-0002", hex: "#792B36", grams: 400 }),
    ]);
    expect(row).toMatchObject({ match: "any", verdict: "enough" });
    expect(row.spool.trackId).toBe("fil-0002");
  });

  it("counts an unopened spool of the right colour as enough", () => {
    const [row] = need(white250, [], [{ material: "PLA", hex: "#FFFFFF", line: "PLA Basic", colour: "White", gramsEach: 1000, count: 2 }]);
    expect(row).toMatchObject({ match: "exact", verdict: "enough", from: "unopened" });
  });
});
