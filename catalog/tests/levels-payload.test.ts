import { describe, it, expect } from "vitest";
import { buildLevelsPayload } from "../scripts/levels-payload.mjs";
import { need } from "../../printer/filament/src/need.mjs";

const snapshot = {
  generatedAt: "2026-11-22T12:00:00.000Z",
  lowGrams: 200,
  levels: [
    { trackId: "fil-0001", shelfId: "bambu-white-1", line: "PLA Basic", colour: "White", material: "PLA",
      hex: "#FFFFFF", grams: 900, confidence: "estimated", slot: "B4" },
  ],
  unopened: [],
};
const sliced = (name: string, filaments: object[]) => ({ name, slice: { status: "sliced", filaments } });
type Payload = { needs: Record<string, Record<string, unknown>[]> };
const build = (models: object) => buildLevelsPayload(snapshot, models, need) as unknown as Payload;

describe("buildLevelsPayload", () => {
  it("adds a need row per filament of each sliced model, keyed by model name", () => {
    const models = {
      models: [
        sliced("sign", [{ slot: 1, type: "PLA", line: "PLA Basic", hex: "#FFFFFF", grams: 250 }]),
        { name: "broken", slice: { status: "failed" } },
      ],
    };
    const payload = build(models);
    expect(Object.keys(payload.needs)).toEqual(["sign"]);
    expect(payload.needs.sign[0]).toEqual({
      slot: 1, grams: 250, match: "exact", verdict: "enough", shortBy: null,
      from: "loaded", trackId: "fil-0001", spoolSlot: "B4", spoolGrams: 900, spoolName: "PLA Basic White",
    });
    expect(payload).toMatchObject({ generatedAt: snapshot.generatedAt, lowGrams: 200, levels: snapshot.levels });
  });

  it("keeps a no-match row with no spool fields", () => {
    const models = { models: [sliced("vase", [{ slot: 1, type: "PETG", line: "PETG Basic", hex: "#00AE42", grams: 80 }])] };
    expect(build(models).needs.vase[0]).toMatchObject({
      verdict: "no-match", trackId: null, spoolSlot: null, spoolGrams: null, spoolName: null,
    });
  });
});
