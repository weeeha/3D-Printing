# Anycubic Chiron: firmware, calibration and test prints

Lab notebook for getting Nick's Anycubic Chiron printing again, 2026-12-06. Two Claude sessions did the work (the second was a fork of the first); everything both of them made or measured is collected here.

## TL;DR

- Firmware: knutwurst Marlin 1.6.0 (DGUS), flashed over USB. Stock settings were saved first.
- Hotend PID tuned. Bed corners levelled to within about 0.1 mm with the clip-on sensor.
- **The bed sits about 4.5 to 4.9 mm below the Z switch point, and that is normal.** With leveling on (`M420 S1`), the firmware drives the nozzle below the switch point by the mesh value. Nothing has to be moved.
- Final calibration: probe offset `M851 Z-18.00` (was -16.80), new 5x5 mesh, saved with `M500` (crc 11601). Paper drags at Z0 in the centre.
- Printed: first-layer squares. Built and uploaded over USB: a whole-bed target test (`TARGET.GCO`). Still to check: photos of both prints, then the 20 mm cube.

## Printer

| Part | What it is |
|---|---|
| Board | Anycubic Trigorilla, USB serial `/dev/cu.usbserial-0001`, 250000 baud |
| Bed | 400 x 400, four knobs under the corners |
| Knobs | Looking from the top, **clockwise raises** the corner, counterclockwise lowers it. About 0.7 mm per turn (measured). Raising too far takes the knob off the bolt |
| Z homing | Two optical fork switches (red PCB), one per upright, on fixed holes. Not adjustable and don't need to be |
| Leveling sensor | Clip-on magnetic mechanical probe, about 18 mm below the nozzle |
| Extruder | Bowden, E 405 steps/mm stock (415 after the flash) |

## Firmware

| | Stock (before) | knutwurst 1.6.0 (after) |
|---|---|---|
| Steps/mm | X80 Y100 Z400 E405 | X80 Y100 Z400 E415 |
| Home offset M206 | Z0 | Z0 |
| Z2 adjust M666 | Z0 | Z0 |
| Probe offset M851 | Z-17.00 | Z-16.80 default, **Z-18.00 calibrated** |

Relevant config (full files in `firmware/knutwurst-1.6.0-config/`): bilinear leveling 5x5 with 15 mm margin, fade height 0, `RESTORE_LEVELING_AFTER_G28`, `Z_SAFE_HOMING` (homes Z at the bed centre), `Z_MULTI_ENDSTOPS`, endstops checked only while homing (`ENDSTOPS_ALWAYS_ON_DEFAULT` off), filament runout runs `M600`.

## What happened, in order

1. Saved stock settings (`firmware/stock-settings-before-flash.txt`), flashed `firmware/CHIRON_DGUS_v1.6.0.hex`, reset EEPROM (`firmware/settings-after-flash-1.6.0.txt`).
2. PID-tuned the hotend (`firmware/pid-tune-hotend.log`).
3. Sliced the first-layer squares and the 20 mm cube, copied both to the SD card (checked byte for byte).
4. Probed the bed over USB. First mesh: about -2.4 mm everywhere.
5. Knob levelling, measured with the sensor after each change (bed at 60 °C, corners in mm):

| Time | Front-left | Front-right | Back-left | Back-right | Corner spread |
|---|---|---|---|---|---|
| 18:22 | -2.89 | -3.30 | -1.21 | -1.50 | 2.09 |
| 18:27 | -2.09 | -3.17 | -1.62 | -1.92 | 1.55 |
| 18:36 | -3.17 | -3.31 | -3.66 | -3.38 | 0.49 |
| 18:38 | -3.42 | -3.44 | -3.37 | -3.28 | **0.16** |

6. At Z0 (leveling off) a 4 mm Allen key fitted under the nozzle in the centre, which matched the sensor. Session 1 wrongly concluded the switches had to move (see Mistakes).
7. Session 2 ran the paper test **with leveling on**. Paper drag came at Z -1.2, so the probe offset became -16.80 - 1.20 = **-18.00**. Re-probed and saved:

```
Bilinear Leveling Grid (19:24, M851 Z-18.00, bed 60 °C), row 0 = front
0 -4.575 -4.745 -4.820 -4.690 -4.570
1 -4.755 -4.875 -4.913 -4.798 -4.655
2 -4.773 -4.858 -4.908 -4.788 -4.683
3 -4.688 -4.823 -4.855 -4.760 -4.635
4 -4.473 -4.663 -4.738 -4.658 -4.545
```

   Corners within 0.11 mm; the middle of the plate sags about 0.35 mm, which the mesh corrects. The clip-on sensor repeated within 0.03 mm across two clip-ons.
8. Printed the first-layer squares from SD.
9. Built the whole-bed target test (3 rings, a cross, 4 corner rings, one 0.2 mm layer), sliced it and uploaded it to the SD over USB as `TARGET.GCO`. It paused with a runout alarm because no filament was loaded; reload and restart it.

## Key findings

- **Below the switch is fine.** The switches only matter while homing. During a print the planner adds the mesh offset after the software-endstop clamp, so `G1 Z1` with the mesh on moved the motors to -1.13 mm (checked on the step counts). That is how the printer always worked.
- **Do the paper test with `M420 S1`.** With leveling off, the nozzle stops at Z0, about 4.5 mm above the bed, and the test seems to show a hardware problem that isn't there.
- **Opening the USB port resets the board.** It loses homing and turns the heaters off. Keep one connection open (`tools/bridge.py`) and never connect during a print.
- **`M190` with the sensor on is dangerous.** It starts the print timer, which arms the runout check. With no filament loaded that runs `M600`, which heats the nozzle to 170 °C next to the sensor. Use `M412 S0` and `M140`, poll `M105`, and restore `M412 S1` before `M500`.
- **Home with the sensor off, probe with it on.** With the sensor clipped on, homing would drive it into the bed.
- **Load filament through the runout sensor before starting a print**, or it pauses and beeps ("Lack of filament or filament monitor abnormal").

## Mistakes made along the way

1. Opened a new USB connection for each command at first, resetting the board every time.
2. Used `M190` with the sensor on; the runout pause heated the nozzle to 170 °C.
3. Gave the knob direction wrong twice before it was checked on the printer.
4. Assumed the thread pitch instead of measuring it (0.7 mm per turn).
5. Asked for a 4-turn raise without checking the thread left; a knob came off.
6. **The big one:** read the 4 mm gap at Z0 (paper test with leveling off) as a hardware fault and told Nick to move the Z switches, then to print longer triggers. The switches sit on fixed holes, and the gap is normal. The fix was the probe offset.

## Files

| Path | What |
|---|---|
| `firmware/` | Flashed hex, stock and post-flash settings, PID log, knutwurst `Configuration.h` / `Configuration_adv.h` |
| `test-prints/first-layer-test-5-squares.*` | Five 0.2 mm squares (corners and centre) |
| `test-prints/cal-cube-20mm.*` | 20 mm calibration cube |
| `test-prints/bed-target-test.*`, `make_target.py` | Whole-bed target test, its generator and a top-view preview |
| `tools/bridge.py` | Keeps one serial session open; append G-code to a command file, read the log |
| `tools/sd_upload.py` | Writes a G-code file to the printer's SD over USB (`M28`/`M29`, checksummed lines) |
| `tools/make_test_models.py` | Builds the squares and cube STLs |
| `tools/pid_tune.py`, `tools/dump_settings.py` | One-shot PID tune and `M503` dump (each opens its own connection, so each resets the board) |
| `logs/2026-12-06-usb-session-*.log` | Every command and reply sent over USB, both sessions |
| `logs/slice-*.log` | CuraEngine slice logs |

### Using the bridge

```bash
uv run -q --with pyserial python3 -I printer/chiron/tools/bridge.py cmd.txt bridge.log
```

```bash
printf "G28\nM105\n" >> cmd.txt
```

Write `STOP` to `cmd.txt` to close the port.

### Slicing

CuraEngine from UltiMaker Cura.app with `anycubic_chiron.def.json`: layer 0.2, 205/200 °C, bed 60, speed 50, first layer 20, 3 walls. For STLs centred on the origin use `mesh_position 0,0` (200,200 shifts them off the bed). After slicing, add `M420 S1` after the `G28` line so the print uses the saved mesh.

## Next

1. Load filament and restart `TARGET.GCO`. Photograph the first layer across the bed; adjust `M851` in 0.05 mm steps if it is too squished or too thin.
2. Photograph the first-layer squares.
3. Print `2-cal-cube-20mm.gcode` from the SD card.
