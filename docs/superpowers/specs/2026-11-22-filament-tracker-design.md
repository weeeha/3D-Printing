# Filament tracker: design

Date: 2026-11-22
Status: draft, waiting for Nick's approval

## TL;DR

A small watcher on the Mac listens to the printer and, at the end of each print,
subtracts the grams each AMS slot used from the spool sitting in that slot. Grams
left per spool show on the existing filament shelf and in the model print panel,
so Nick can (1) plan the next print ("is there enough white for this?") and
(2) see what to reorder. Prints the watcher misses get logged through Claude.

## Why

Nick said what the numbers are for: "I will plan next prints and will understand
when to get new filament." Two jobs:

1. **Plan a print.** Before slicing or printing a model, know whether each colour
   it needs has enough grams left, and which loaded spool to put it on (the clankers
   sign on 2026-11-22 needed about 250 g white; B4 was full, A2 nearly empty).
2. **Reorder on time.** See which spools are running low, early enough to order
   before a print stops halfway.

This reverses a non-goal of the filament shelf design (2026-08-17): "Gram-level
remaining-weight tracking. Three coarse states only." The coarse states stay as a
manual override; grams become the default signal.

## Goals

- Grams left for every spool on the shelf, with how sure the number is.
- Automatic counting of finished, cancelled and failed prints while the Mac is awake.
- A "have enough?" answer per filament of a sliced model.
- A reorder list: spools under a threshold, with the product line and colour to buy.
- Claude can read levels and log a missed print in one command.

## Non-goals

- Starting, stopping or changing prints. The tracker only listens.
- Ordering filament automatically.
- Live levels on the deployed Vercel catalog. Levels are local; a deploy carries a
  snapshot at most.
- Spoolman, Home Assistant or any server beyond the Mac.

## Anti-goals (would make it a failure even if it runs)

- **Numbers that look exact but drift silently.** Every level shows when it was last
  weighed and how many prints since then were estimated or missed.
- **Blocking or nagging.** It never stops a print and never pops up during one.
- **Leaking the access code.** It reads `~/.config/bambu/printer.env` and never
  writes the code into the repo, logs or the ledger.

## Constraints

- Printer: Bambu P1P with enclosure kit (Studio preset says P1S), serial
  `01S00C342500194`, two AMS units (A and B, 8 slots) plus the external spool.
  Firmware has Bambu's authorization control: LAN commands need Developer Mode,
  but reading the MQTT report does not (per mcp-3d-printer-server's SETUP.md;
  **unverified on this printer**, see spike S3).
- Of the ~78 spools bought, 19 Amazon spools have no RFID (AMS `remain` = -1).
  Bambu spools report a remaining percent, coarse but useful as a cross-check.
- The watcher only counts while the Mac is awake and on the printer's network.
- P1 printers accept a small number of simultaneous MQTT clients. The watcher,
  Bambu Studio and the printer MCP may compete (spike S3).
- Repo rules: never push to `main`; the watcher must never commit or push.

## Approaches considered

1. **Background watcher (chosen).** Listens to the printer, subtracts per-slot grams
   at print end, checks against RFID percent. Automatic for prints from Bambu Studio
   or the phone; misses prints while the Mac sleeps.
2. **Logging through Claude.** Read grams from the 3MF when Nick says he printed.
   No background process, but every forgotten print is lost. Kept as the fallback
   for prints the watcher missed.
3. **RFID percent only.** Almost no work, blind on the 19 Amazon spools and only as
   precise as the printer's percent.

Nick picked 1 with 2 as fallback ("Okay" to the recommendation, 2026-11-22).

## Design

### Ledger (source of truth)

An append-only event log, `printer/levels/events.jsonl`, gitignored: the watcher
runs unattended and must not create commits. One JSON object per line:

| Event | Fields | Written by |
|---|---|---|
| `weigh` | spool id, gross g, tare g, at | Nick via CLI |
| `load` / `unload` | spool id, slot (`A1`..`B4`, `ext`), at | CLI, or watcher when it can tell (RFID) |
| `print` | job name, started, ended, outcome, progress %, grams per slot, grams source, counted by | watcher or CLI |
| `rfid` | slot, tray uuid, remain %, at | watcher, on change only |
| `note` | free text | anyone |

Current grams for a spool = last `weigh` net grams (or 1000 g for an unopened
spool, 0 for one marked Gone) minus the grams of every `print` after it on the
slot the spool was loaded in at that time. Each level carries a confidence:
weighed and fully counted, estimated (includes partial or RFID-only prints), or
unknown (a print on that slot was missed or the slot had no spool assigned).

Spool ids are the shelf's existing ids from `catalog/src/data/spools.json`
(built from `printer/orders.csv` and `orders-amazon.csv`). Tare per spool type
lives in a small table (Bambu reusable spool, Bambu cardboard, each Amazon brand),
measured once.

### Watcher

- A launchd agent (`com.nickv.filament-watch`, KeepAlive) on the Mac.
- Reads host, serial and access code from `~/.config/bambu/printer.env`.
- Connects to the printer's local MQTT (port 8883, TLS, user `bblp`), subscribes to
  the report topic and asks for a full report on connect. It publishes nothing else.
- Tracks the job lifecycle from `gcode_state` (PREPARE, RUNNING, FINISH, FAILED,
  PAUSE, IDLE). At job start it records the job name and AMS mapping; at the end it
  writes one `print` event.
- **Grams per slot:** download the job's sliced 3MF from the printer over FTPS,
  read `Metadata/slice_info.config` (grams per filament) and map filaments to slots
  with the job's AMS mapping. A cancelled or failed job counts grams × progress %
  and is marked estimated. If the file can't be read (spike S1), it falls back to
  the change in RFID percent for Bambu spools and marks non-RFID slots unknown.
- Writes `rfid` events when a tray's uuid or percent changes, and a `load` event
  when an RFID uuid that maps to a known spool appears in a slot.
- Logs to `~/Library/Logs/filament-watch.log` with the access code redacted.

### CLI (`printer/levels`)

For Nick and for Claude; same code as the watcher's ledger reader.

- `levels show`: every spool with grams, confidence, slot, last weighed.
- `levels weigh <spool> <gross g>`: record a weigh-in.
- `levels load <spool> <slot>` / `unload <slot>`: say which spool is where (needed
  for non-RFID spools).
- `levels need <file.3mf>`: per filament of a sliced model, the grams it needs and
  which spools (loaded first) have enough.
- `levels reorder`: spools under the threshold, grouped by product line and colour.
- `levels log-print <file.3mf> --slots A1,B4`: the fallback for a missed print.
- `levels gaps`: what the ledger can't vouch for: windows when the watcher was
  down, slots whose tray changed with no matching `load`, and RFID percent drops
  no counted print explains. A P1 keeps no job history over MQTT, so gaps come
  from these signals, not from the printer's history. Claude offers to log them.

### Shelf and model page

- `build:data` also reads the ledger and writes `src/data/levels.json` (gitignored),
  so local `npm run dev` shows live levels.
- Shelf (rack and grid): each spool shows a grams bar and number, with the
  confidence as a small mark. The manual Have / Running low / Gone status stays and
  wins when set; "Running low" becomes automatic below the threshold.
- Models page `PrintPanel`: for a sliced model, each filament row gets "enough /
  short by N g" against the best matching spool, loaded spools first.
- The Vercel deploy shows no levels unless a snapshot is built in on purpose.

### Thresholds

Default "running low" at 200 g, set in one config value. Reorder list sorts by
grams left, then by how often that colour was printed in the last 60 days.

## Spikes before building (each ends in a yes/no and a note in this doc)

- **S1** Can the watcher read back the sliced 3MF over FTPS for a job Bambu Studio
  sent, both LAN and cloud-sent? Does `slice_info.config` give grams per filament?
- **S2** Which report fields carry the AMS mapping, tray uuid and remain % on this
  firmware?
- **S3** Does reading the report work without LAN Only and Developer Mode, and can
  the watcher, Bambu Studio and the printer MCP connect at the same time?

### Spike results (2026-11-22, firmware 01.10.00.00, AMS 01.00.06.83)

- **S1: yes, for jobs the printer keeps.** FTPS on 990 lists `/cache`, which holds
  each recent job as `<name>.3mf` (or `<name>.gcode.3mf`) plus `_plate_1.gcode`,
  back to August. The 3MF of the last job (`m5_nuts`, which carries a cloud task id)
  downloads, and `parseSliceInfo` returns `used_g` per filament (0.29 g, 664 s).
  Not yet seen: a job sent from Bambu Studio over LAN. Note: `parseSliceInfo` keeps
  type and colour but drops `tray_info_idx` (GFA00 Basic, GFA01 Matte), which the
  watcher needs to tell PLA Basic from PLA Matte; Task 6 reads it.
- **S2: partly.** An idle report carries, per tray, `remain` (percent of
  `tray_weight`, 1000 g), `tray_uuid`, `tag_uid`, type, sub-brand and colour, plus
  `gcode_state`, `subtask_name`, `task_id` and `mc_percent`. All 8 loaded spools are
  Bambu RFID spools (`tray_is_bbl_bits` ff), so the non-RFID `remain = -1` case was
  not seen. Which tray fed a print (AMS mapping) is not in an idle report; it needs
  one real print.
- **S3: reading yes, sharing not yet tested.** The MCP and the probe both read
  status and the SD card with only the access code: no LAN Only, no Developer Mode.
  Bambu Studio was closed, so connecting alongside it is untested.
- **Model.** The firmware reports P1P; Nick's slices use the P1S preset
  (`printer_model_id` C12), so `BAMBU_MODEL=p1s`.

## Settled after the builder check (Claude's calls)

1. **Spool identity.** Shelf ids (`source-line-colour-N`) renumber when the
   orders CSV changes, so the ledger does not key on them alone. A spool becomes
   tracked the first time it is weighed or loaded: the CLI writes a `track` event
   with a new permanent id (`fil-0001`...) plus the shelf id and product line and
   colour at that moment. The shelf joins on the permanent id. Unopened identical
   spools stay a count per product line and colour, not individuals; `load` of
   such a line picks an already opened one first. No physical labels.
2. **Tare.** A tare table per spool kind (Bambu reusable spool, Bambu cardboard
   spool, each Amazon brand) seeded from one measured empty spool each. Until a
   kind is measured, the CLI uses the maker's stated weight and marks the level
   estimated, never refusing. Bundles below 1 kg (the 4 × 250 g glow set, 0.5 kg
   support) start at their stated net weight, not 1000 g.
3. **Spikes are a gate.** Build order: S1 to S3 first, run by Claude through the
   printer MCP and a throwaway script once the access code is in, each ending in a
   yes/no written into this doc. Then the ledger and CLI against recorded fixtures,
   then the watcher, then the UI. If S1 fails, the grams source for the watcher
   becomes the sliced project Bambu Studio last sent (its 3MF on disk, if one can be
   located reliably), else the Claude fallback; this doc gets updated before the
   watcher is built.
4. **Slot changes.** The watcher compares each tray's type, colour and uuid between
   reports. An unexplained change marks the slot "load needed", moves it to
   `levels gaps`, and counts later prints on it as unknown until a `load` arrives.
5. **Matching a model's filament to a spool.** Material must match exactly
   (PLA never stands in for PETG). Then same product line and colour name; else
   the nearest colour in OKLab within a tolerance, shown as "close match", never
   as "enough".
6. **Failed and cancelled prints** count grams × progress % and stay estimated;
   for Bambu spools the next RFID reading corrects the level.
7. **One ledger.** Path from `FILAMENT_LEDGER`, default
   `~/ClaudeCode Projects/3D Printing/printer/levels/` (the main clone, gitignored).
   Worktrees read and write that same folder, never their own copy.
8. **No levels file** (Vercel, or before the first weigh-in): the shelf and
   `PrintPanel` fall back to manual status silently; the build never fails on it.

## Decided by Nick

- Purpose: plan next prints and know when to reorder.
- **No starting weigh-in** ("No, estimate instead", 2026-11-22). Starting levels:
  loaded Bambu spools = AMS remain % × stated net weight; unopened spools = stated
  net weight; spools marked Gone = 0; loaded non-RFID spools = unknown until Nick
  gives an eyeball fraction (`levels guess <spool> half`) or the spool runs out
  (`levels empty <slot>` sets 0, which also back-calibrates the prints counted on it).
  All start as "estimated". `levels weigh` stays available for later, and a
  weigh-in always overrides an estimate. The tare table is only needed once Nick
  weighs something.
- Approach 1 with 2 as fallback.
- Use the existing mcp-3d-printer-server for Claude's printer access, read tools
  allowed, control tools ask (installed 2026-11-22).

## Claude's calls (correct any of these)

- Ledger is local and gitignored; no auto-commits.
- Starting levels come from estimates, not a weigh-in (Nick's call, below).
- Threshold 200 g.
- Manual shelf status stays as an override.
- Levels on the local catalog only, not live on Vercel.

## Left to the builder

- Language for watcher and CLI (Python with `uv`, or Node next to the catalog),
  the MQTT and FTPS libraries, file layout under `printer/levels/`, test fixtures
  (recorded MQTT reports and a sample 3MF), and the exact bar design (run unslop
  before and after the UI change).
