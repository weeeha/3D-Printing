import { describe, it, expect } from "vitest";
import { effectiveStatus, fractionLeft, gramsLabel, gramsSentence, needText, levelsBySpool, type Level, type NeedRow } from "@/lib/levels";

const level = (over: Partial<Level> = {}): Level => ({
  trackId: "fil-0001", shelfId: "bambu-white-1", line: "PLA Basic", colour: "White", material: "PLA",
  hex: "#FFFFFF", grams: 650, confidence: "estimated", slot: "B4", ...over,
});
const row = (over: Partial<NeedRow> = {}): NeedRow => ({
  slot: 1, grams: 250, match: "exact", verdict: "enough", shortBy: null, from: "loaded",
  trackId: "fil-0001", spoolSlot: "B4", spoolGrams: 900, spoolName: "PLA Basic White", ...over,
});

describe("effectiveStatus", () => {
  it("falls back to the manual status with no level", () => {
    expect(effectiveStatus("have", undefined, 200)).toBe("have");
    expect(effectiveStatus("low", undefined, 200)).toBe("low");
  });
  it("turns running low on by itself under the threshold", () => {
    expect(effectiveStatus("have", level({ grams: 150 }), 200)).toBe("low");
  });
  it("lets a manual Gone win over a level", () => {
    expect(effectiveStatus("gone", level({ grams: 600 }), 200)).toBe("gone");
  });
  it("keeps an unknown level on the manual status", () => {
    expect(effectiveStatus("have", level({ grams: null, confidence: "unknown" }), 200)).toBe("have");
  });
});

describe("fractionLeft", () => {
  it("is grams over the spool's stated weight, clamped", () => {
    expect(fractionLeft(level({ grams: 250 }), 1)).toBe(0.25);
    expect(fractionLeft(level({ grams: 1200 }), 1)).toBe(1);
    expect(fractionLeft(level({ grams: null }), 1)).toBeNull();
    expect(fractionLeft(undefined, 1)).toBeNull();
  });
});

describe("labels", () => {
  it("marks estimates with a tilde and unknown with a question mark", () => {
    expect(gramsLabel(level({ confidence: "counted", grams: 650 }))).toBe("650 g");
    expect(gramsLabel(level({ grams: 649.6 }))).toBe("~650 g");
    expect(gramsLabel(level({ grams: null, confidence: "unknown" }))).toBe("? g");
  });
  it("says it in words for screen readers and the grid", () => {
    expect(gramsSentence(level())).toBe("About 650 g left, in B4");
    expect(gramsSentence(level({ confidence: "counted", slot: null }))).toBe("650 g left, weighed");
    expect(gramsSentence(level({ grams: null, confidence: "unknown" }))).toBe("Grams left unknown, in B4");
  });
});

describe("needText", () => {
  it("names the spool that covers the print", () => {
    expect(needText(row(), "PLA")).toBe("Enough: PLA Basic White in B4 has 900 g");
    expect(needText(row({ from: "unopened", spoolSlot: null, spoolGrams: 1000 }), "PLA")).toBe("Enough: a sealed PLA Basic White");
  });
  it("says how short", () => {
    expect(needText(row({ verdict: "short", shortBy: 170, spoolGrams: 80, spoolSlot: "A2" }), "PLA")).toBe("Short by 170 g: PLA Basic White in A2 has 80 g");
  });
  it("is honest about close colours, unknown levels and missing material", () => {
    expect(needText(row({ match: "close", verdict: "unknown" }), "PLA")).toBe("Only a close colour on the shelf: PLA Basic White");
    expect(needText(row({ verdict: "unknown", spoolGrams: null }), "PLA")).toBe("Level unknown: PLA Basic White in B4");
    expect(needText(row({ match: "none", verdict: "no-match", spoolName: null, spoolSlot: null }), "PETG")).toBe("No PETG spool on the shelf");
  });
});

describe("levelsBySpool", () => {
  it("indexes tracked spools by shelf id", () => {
    const map = levelsBySpool({ generatedAt: "", lowGrams: 200, levels: [level()], unopened: [], needs: {} });
    expect(map.get("bambu-white-1")?.trackId).toBe("fil-0001");
    expect(levelsBySpool(null).size).toBe(0);
  });
});
