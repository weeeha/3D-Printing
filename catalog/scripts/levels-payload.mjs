/**
 * What the catalog page fetches as public/levels.json: the filament ledger's
 * snapshot plus, for every sliced model, whether the shelf has enough of each
 * filament. Pure; build-spools.mjs does the reading and writing.
 */
export function buildLevelsPayload(snapshot, models, need) {
  const needs = {};
  for (const model of models.models ?? []) {
    if (model.slice?.status !== "sliced") continue;
    needs[model.name] = need(model.slice.filaments, snapshot.levels ?? [], snapshot.unopened ?? []).map((r) => ({
      slot: r.filament.slot,
      grams: r.grams,
      match: r.match,
      verdict: r.verdict,
      shortBy: r.shortBy,
      from: r.from,
      trackId: r.spool?.trackId ?? null,
      spoolSlot: r.spool?.slot ?? null,
      spoolGrams: r.from === "unopened" ? r.spool?.gramsEach ?? null : r.spool?.grams ?? null,
      spoolName: r.spool ? `${r.spool.line} ${r.spool.colour}` : null,
    }));
  }
  return {
    generatedAt: snapshot.generatedAt,
    lowGrams: snapshot.lowGrams,
    levels: snapshot.levels ?? [],
    unopened: snapshot.unopened ?? [],
    needs,
  };
}
