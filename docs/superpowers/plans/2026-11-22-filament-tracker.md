# Filament Tracker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Track grams left per spool from what the printer reports, so Nick can plan prints and reorder on time.

**Architecture:** An append-only ledger (`events.jsonl`) is the only state. Pure functions fold events into levels; a CLI writes events and a JSON snapshot; a launchd watcher turns the printer's MQTT reports into events; the catalog reads the snapshot. Everything printer-facing is read-only.

**Tech Stack:** Node 26 ESM (`.mjs`, like `catalog/scripts`), vitest 2, `mqtt` (MQTT over TLS), `basic-ftp` (implicit FTPS), `fflate` (3MF unzip). Reuses `parseSliceInfo` from `catalog/scripts/slice-lib.mjs`.

**Spec:** `docs/superpowers/specs/2026-11-22-filament-tracker-design.md`

## Global Constraints

- Never publish to the printer except the one `pushall` status request. No print, pause, stop, heat or AMS commands anywhere in the code.
- Credentials come only from `~/.config/bambu/printer.env` (`PRINTER_HOST`, `BAMBU_SERIAL`, `BAMBU_TOKEN`). Never write `BAMBU_TOKEN` to the ledger, the snapshot, logs, fixtures or git.
- Ledger dir: `process.env.FILAMENT_LEDGER`, default `~/ClaudeCode Projects/3D Printing/printer/levels/`. Worktrees use the same dir. `printer/levels/` is gitignored.
- The watcher never commits, pushes or edits tracked files.
- Running-low threshold: 200 g, one constant `LOW_GRAMS`.
- Confidence values: `"counted"` (weighed, all prints counted), `"estimated"`, `"unknown"`.
- Slots: `A1`..`A4`, `B1`..`B4`, `ext`. AMS tray index `t` in AMS unit `u` maps to `${"AB"[u]}${t+1}`; tray 254/255 map to `ext`.
- Starting levels (Nick, 2026-11-22): loaded RFID spool = remain% × stated net; unopened = stated net; Gone = 0; loaded non-RFID = unknown until `guess` or `empty`. All start `"estimated"`.
- Material must match exactly in `need`; a colour match by OKLab distance is reported as `"close"`, never as enough.
- No levels snapshot → catalog falls back to manual status; build never fails on it.
- Branch `claude/filament-tracker`; never push to `main`.

## Review Focus

- **Watcher restarts mid-print** (Mac sleeps, launchd restart): the job is resumed by `subtask_name` and counted once, not zero or twice. Test in Task 6.
- **Same file printed twice in a row:** two `print` events, distinguished by `task_id`/start time. Test in Task 6.
- **P1 sends partial (delta) reports**, not full ones: tracker state merges deltas and never reads a missing field as "tray empty". Test in Task 6.
- **Half-written last ledger line** (power loss): reader skips it with a warning and keeps going. Test in Task 1.
- **Print from the external spool** (tray 254): grams go to whatever is loaded on `ext`, or to unknown. Test in Task 2.

---

### Task 0: Spikes S1 to S3 (gate, needs the access code)

**Files:**
- Create: `printer/filament/spike/probe.mjs` (throwaway, deleted in Task 7)
- Modify: `docs/superpowers/specs/2026-11-22-filament-tracker-design.md` (spike results section)
- Create: `printer/filament/test/fixtures/reports/*.json` (recorded reports, token-free)

- [ ] **Step 1:** Confirm `PRINTER_HOST` and `BAMBU_TOKEN` are set (`grep -c '^BAMBU_TOKEN=.\+' ~/.config/bambu/printer.env` prints 1). If 0, stop and ask Nick.
- [ ] **Step 2 (S3):** In a new session, call the printer MCP's `get_printer_status` and `get_printer_filaments`. Pass = AMS trays returned without LAN-only/Developer Mode. Then run `probe.mjs --listen 120` while Bambu Studio's Device tab is open; pass = both stay connected.
- [ ] **Step 3 (S2):** `probe.mjs --listen` through one short real print (Nick starts it from Bambu Studio). Save every report to fixtures with serial and IP replaced by placeholders. Record which fields carry `gcode_state`, `subtask_name`, `task_id`, `mc_percent`, AMS mapping, `tray_uuid`, `remain`.
- [ ] **Step 4 (S1):** `probe.mjs --ftp-list` then `--ftp-get <file>` for that job. Pass = a `.3mf` (or `_plate_1.gcode` plus `.3mf`) is readable and `parseSliceInfo` returns grams per filament. Save the job's `slice_info.config` as `test/fixtures/slice_info_sample.xml`.
- [ ] **Step 5:** Write yes/no per spike into the design doc. If S1 fails, stop and update the design (grams source) before Task 6. Commit fixtures and doc.

### Task 1: Ledger store

**Files:**
- Create: `printer/filament/package.json` (`"type": "module"`, deps `mqtt`, `basic-ftp`, `fflate`; dev `vitest`; bin `levels` → `bin/levels.mjs`)
- Create: `printer/filament/src/ledger.mjs`
- Modify: `.gitignore` (add `printer/levels/`, `printer/filament/node_modules/`)
- Test: `printer/filament/test/ledger.test.mjs`

**Interfaces:**
- Produces: `ledgerDir(env = process.env): string`; `readEvents(dir): {events: Event[], warnings: string[]}`; `appendEvent(dir, event): Event` (adds `at` ISO string if absent); `nextTrackId(events): string` (`fil-0001`…).
- `Event` = `{type, at, ...}` with `type` in `track | weigh | guess | empty | load | unload | print | rfid | watch | note`.

- [ ] **Step 1:** Tests: `readEvents` on a dir with 3 valid lines and a truncated 4th returns 3 events and 1 warning; `appendEvent` then `readEvents` round-trips; `nextTrackId` after `fil-0007` gives `fil-0008`; `ledgerDir({})` ends with `3D Printing/printer/levels`; `ledgerDir({FILAMENT_LEDGER:"/x"})` is `/x`; an event with key `BAMBU_TOKEN` or any value equal to the env token throws.
- [ ] **Step 2:** Run `npx vitest run test/ledger.test.mjs` → FAIL.
- [ ] **Step 3:** Implement in `src/ledger.mjs`. Append with one `appendFileSync` per line.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(filament): append-only ledger`.

### Task 2: Levels (pure fold)

**Files:**
- Create: `printer/filament/src/levels.mjs`, `printer/filament/src/spools.mjs`
- Test: `printer/filament/test/levels.test.mjs`

**Interfaces:**
- Consumes: `Event` (Task 1); catalog `Spool` objects from `catalog/src/data/spools.json`.
- `track` events carry `{trackId, shelfId, trayUuid?}`; `rfid` events carry `{slot, trayUuid, remain}`.
- Produces: `statedNetGrams(spool): number` (uses `weightKg`, with an override map for the TRONXY 4×250 g bundle → 250 g each); `computeLevels(events, spools): Level[]` where `Level = {trackId, shelfId, line, colour, material, hex, grams: number|null, confidence, slot: string|null, lastWeighed: string|null, sincePrints: number}`; `unopenedCounts(events, spools): {line, colour, material, count}[]`; `LOW_GRAMS = 200`.

- [ ] **Step 1:** Tests, each a small event list:
  - `track` + `rfid` remain 40 on a 1000 g Bambu spool loaded in `A1` → 400 g, `"estimated"`.
  - `track` + `load A3` (non-RFID), no guess → `grams: null`, `"unknown"`.
  - `guess half` → 500 g estimated; then `weigh` gross 812 tare 250 → 562 g `"counted"`.
  - `print` with `{A1: 30.5}` after `load A1` → minus 30.5; a print on `A1` before the `load` is not charged.
  - `print` with `outcome:"cancelled", progress:40, grams {B4: 100}` → minus 40 g and confidence drops to `"estimated"`.
  - `empty A3` after two counted prints totalling 120 g with no start level → level 0; the spool's start is back-filled as 120 g.
  - print on `ext` with nothing loaded on `ext` → no spool charged, the print is listed by `gaps` (Task 5).
  - `unopenedCounts`: 3 shelf spools of one line+colour, 1 tracked → count 2.
  - RFID follows the spool: `fil-0003` tracked with `trayUuid U` in `A1`, later an `rfid` event with uuid `U` in `B2` → `fil-0003` occupies `B2` and `A1` is empty, with no `load` event needed.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Slot occupancy is a time-ordered walk of `load`/`unload` events; a print is charged to the spool occupying each slot at the print's `started` time.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(filament): fold ledger into per-spool levels`.

### Task 3: Matching a model to spools

**Files:**
- Create: `printer/filament/src/oklab.mjs`, `printer/filament/src/need.mjs`
- Test: `printer/filament/test/need.test.mjs`

**Interfaces:**
- Consumes: `Level` (Task 2); `parseSliceInfo` from `../../catalog/scripts/slice-lib.mjs`.
- Produces: `deltaE(hexA, hexB): number` (OKLab Euclidean ×100); `CLOSE_DE = 8`; `need(filaments: {slot, type, hex, grams}[], levels: Level[]): NeedRow[]` where `NeedRow = {filament, grams, match: "exact"|"close"|"none", spool: Level|null, verdict: "enough"|"short"|"unknown"|"no-match", shortBy: number|null}`.

- [ ] **Step 1:** Tests: PLA white 250 g vs loaded PLA white 900 g → exact, enough; vs PETG white only → `no-match`; vs PLA off-white (deltaE < 8) → `close` and verdict never `"enough"` (it is `"unknown"`); exact match with 80 g → `short`, `shortBy: 170`; exact match with `grams:null` → `unknown`; loaded spools are preferred over unloaded with more grams; `deltaE("#FFFFFF","#FFFFFF") === 0`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement (sRGB → linear → OKLab, standard matrices). **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(filament): match sliced filaments to spools`.

### Task 4: CLI

**Files:**
- Create: `printer/filament/bin/levels.mjs`, `printer/filament/src/cli.mjs`, `printer/filament/src/snapshot.mjs`
- Test: `printer/filament/test/cli.test.mjs`

**Interfaces:**
- Consumes: Tasks 1 to 3.
- Produces: `run(argv: string[], {dir, spools, now}): {stdout: string, code: number}`; `writeSnapshot(dir, levels, unopened): void` writing `<dir>/levels.json` = `{generatedAt, lowGrams, levels, unopened}`.
- Commands: `show`, `track <shelfId>`, `weigh <spool> <gross> [--tare g]`, `guess <spool> <quarter|half|three-quarters|full|grams>`, `empty <slot>`, `load <spool> <slot>`, `unload <slot>`, `need <file.3mf>`, `reorder`, `log-print <file.3mf> --slots <filamentSlot=amsSlot,...> [--progress N]`, `gaps`. `<spool>` accepts a track id or a shelf id; a shelf id that is not tracked yet is tracked first. `load` of a line+colour with several untracked copies picks an already opened one first.

- [ ] **Step 1:** Tests on a temp dir: `load` then `show` lists the spool in its slot; `weigh` without `--tare` and no measured tare uses stated tare and marks estimated; `need <tmp>.3mf` (zipped in the test with fflate from `test/fixtures/slice_info_sample.xml` at `Metadata/slice_info.config`) prints one row per filament with verdict; `reorder` lists only spools under 200 g plus lines with zero unopened, sorted by grams left, then by grams printed in that colour in the last 60 days (descending); every mutating command rewrites `levels.json`; unknown command → code 2 and usage text.
- [ ] **Step 2:** FAIL. **Step 3:** Implement (no CLI framework; plain argv parsing). **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(filament): levels CLI and snapshot`.

### Task 5: Gaps

**Files:**
- Create: `printer/filament/src/gaps.mjs`
- Test: `printer/filament/test/gaps.test.mjs`

**Interfaces:**
- Produces: `findGaps(events): Gap[]`, `Gap = {kind: "watcher-down"|"slot-changed"|"rfid-drop"|"uncharged-print", slot?, from, to?, detail}`. `levels gaps` prints these.

- [ ] **Step 1:** Tests: `watch` down at 10:00 and up at 14:00 → one `watcher-down`; `rfid` for `A2` drops 30 % with no print between → `rfid-drop`; a `slot-changed` load-needed marker with no later `load` → listed; the `ext` print from Task 2 → `uncharged-print`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. **Step 5:** Commit `feat(filament): gaps report`.

### Task 6: Report tracker (pure)

**Files:**
- Create: `printer/filament/src/tracker.mjs`
- Test: `printer/filament/test/tracker.test.mjs` (uses Task 0 fixtures)

**Interfaces:**
- Produces: `createTracker(saved?: TrackerState)` returning `{ingest(report: object, now: string): Event[], state(): TrackerState, needsFile(): string|null}`; `attachSliceInfo(state, sliceInfoXml, amsMapping): void` resolves filament grams to slots via `slotName(amsUnit, tray)`.
- Event output: `print` at job end (`FINISH` → `outcome:"finished"`, `FAILED` → `"failed"`, state back to `IDLE` from `RUNNING`/`PAUSE` without finish → `"cancelled"`), `rfid` on uuid or remain change, `note` of kind `slot-changed` when a non-RFID tray's type or colour changes.

- [ ] **Step 1:** Tests replaying fixture sequences: full print → exactly one `print` event with grams per slot; delta report missing `ams` keeps previous trays; restart from saved state mid-`RUNNING` then `FINISH` → one event; same `subtask_name` printed twice → two events with different `task_id`; cancelled at 40 % → `progress:40`; RFID remain 52→51 → one `rfid` event, 51→51 → none.
- [ ] **Step 2:** FAIL. **Step 3:** Implement; `needsFile()` returns the job's file name once `RUNNING` starts and slice info is missing. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(filament): turn printer reports into ledger events`.

### Task 7: Watcher daemon and launchd

**Files:**
- Create: `printer/filament/bin/watch.mjs`, `printer/filament/src/printer-io.mjs`, `printer/filament/launchd/com.nickv.filament-watch.plist`, `printer/filament/install-watch.sh`
- Delete: `printer/filament/spike/`
- Test: `printer/filament/test/printer-io.test.mjs`

**Interfaces:**
- Consumes: `createTracker` (Task 6), `appendEvent`/`ledgerDir` (Task 1), `writeSnapshot` (Task 4).
- Produces: `loadPrinterEnv(path): {host, serial, token}`; `redact(text, token): string`; `connectReports({host, serial, token}, onReport)` (subscribes `device/<serial>/report`, publishes only `{"pushing":{"command":"pushall"}}` to `device/<serial>/request`); `fetchSliceInfo({host, token}, fileName): Promise<string|null>`.

- [ ] **Step 1:** Tests: `redact` removes the token everywhere; `loadPrinterEnv` throws a clear message when a value is empty; a grep test asserts no string `"print"` command object (`project_file`, `stop`, `pause`, `resume`, `gcode_line`) appears in `src/` or `bin/`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. `watch.mjs` keeps tracker state in `<ledger>/tracker-state.json`, writes `watch` up/down events, reconnects with backoff, logs to `~/Library/Logs/filament-watch.log` through `redact`. Plist: `KeepAlive true`, `RunAtLoad true`, absolute node path. `install-watch.sh` copies the plist to `~/Library/LaunchAgents` and `launchctl bootstrap`s it. **Step 4:** PASS.
- [ ] **Step 5:** Live check: install, start a short print, confirm one `print` event and an updated `levels.json`. Commit `feat(filament): launchd watcher`.

### Task 8: Catalog shows levels

**Files:**
- Modify: `catalog/scripts/build-spools.mjs` (copy `<ledger>/levels.json` to `src/data/levels.json` if present, else write `{"levels":[],"unopened":[]}`)
- Modify: `catalog/.gitignore` (add `src/data/levels.json`)
- Create: `catalog/src/lib/levels.ts` (types mirroring Task 4 snapshot, `levelFor(spoolId)`, `isLow`)
- Modify: `catalog/src/components/Spool.tsx`, `catalog/src/components/models/PrintPanel.tsx`
- Test: `catalog/tests/levels.test.ts`

- [ ] **Step 0:** Run `unslop` constraints before touching UI.
- [ ] **Step 1:** Tests: empty snapshot → every spool falls back to its manual status; a level of 150 g → `isLow` true; manual `gone` wins over a level of 600 g; `PrintPanel` helper returns `short by 170 g` text for the Task 3 example.
- [ ] **Step 2:** FAIL. **Step 3:** Implement: grams bar and number on each spool with a small confidence mark; "Running low" automatic under 200 g; per-filament "enough / short by N g / close match / unknown" row in `PrintPanel`, reusing Task 3's logic through the snapshot (no Node imports in the client). **Step 4:** PASS, plus `npm test` all green.
- [ ] **Step 5:** `npm run dev`; check shelf and a model's print panel in the Browser pane at 375 and 1280 px, light and dark, and in Safari via headless WebKit. Run `unslop` audit. Screenshot.
- [ ] **Step 6:** Commit `feat(catalog): show grams left and enough-for-this-print`.

### Task 9: Docs and handoff

**Files:**
- Modify: `README.md` (one section: what the tracker does, `levels` commands, where the ledger lives, how to stop the watcher)
- Modify: `printer/P1S.md` (link to the tracker; model note P1P + enclosure)

- [ ] **Step 1:** Write the sections. **Step 2:** `cd printer/filament && npx vitest run` and `cd catalog && npm test` both pass. **Step 3:** Commit `docs: filament tracker`.
