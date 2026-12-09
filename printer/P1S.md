# Bambu Lab P1S

## Machine
- Enclosed CoreXY, build volume **256 x 256 x 256 mm**.
- AMS fitted, multi-colour via filament-slot assignment baked into the `.3mf`.
- Ships with a **hardened steel 0.4 mm nozzle** (verify if it has been swapped).

## Filament on hand
| Filament | Slot use | Notes |
|---|---|---|
| CMYK kit (cyan / magenta / yellow / black) | AMS colour work | Bambu 4-colour set |
| Black | Structural, sign bodies | |
| White | Sign faces, diffusers | |
| Purple sparkle (glitter PLA) | Feature / sculpture | See constraint below |

## Design constraints

**Glitter PLA is abrasive and detail-limited.** The flakes wash out fine
features below roughly 0.8 mm, so sparkle parts want bold, chunky geometry:
sculpture and sign bodies, not fine text, thin ribs or printed threads.
Abrasive filament also wears brass nozzles, which is why the hardened steel
nozzle matters.

**Multi-colour is geometry, not paint.** Each colour is a separate body/object
assigned to an AMS slot. A model exported as a single fused mesh loses this.
Design colour separation into the model from the start.

**Read the live AMS before colour work.** Bambu Studio's filament colours
drift slightly out of sync with what is actually loaded, and Nick ends up
overwriting them by hand. Before assigning colours or slots, or delivering a
multi-colour `.3mf`, read the AMS from the printer:
`cd printer/filament && node bin/levels.mjs ams` (add `--json` for scripts).
It prints one line per slot (A1..B4, then `ext`) with `tray_type`, the
`tray_color` hex, the sub-brand and `remain` ("unknown" when the printer
reports a negative value). Use those hex values, not Studio's cached colours
or notes, and list which Studio slots need their colour overwritten. It
connects once and disconnects, since the P1 allows only a few MQTT clients.

**Starting prints.** `node bin/send.mjs <file.gcode.3mf> --tray A2 --plate-clear` uploads over
FTPS and sends the start command, but firmware 01.10.00.00 ignores third-party start commands
(checked 2026-12-09) unless LAN-only + Developer mode is on. Start from Bambu Studio and pick the
AMS slot in its filament mapping. Reads (`levels.mjs`, `send.mjs --status`) still work.

## Calibration
Results go here as they are run: flow ratio, temperature tower, tolerance /
fit-test coupons per filament. `CreativeToolkit-Physical` already has a
`calibration_tile` worth re-running per filament.
