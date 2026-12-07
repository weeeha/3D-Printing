"""Write a G-code file onto the Chiron's own SD card over USB (M28/M29), with line numbers and checksums.

Never run while the printer is printing: opening the port resets the board.
Usage: sd_upload.py <local.gcode> <SDNAME.GCO>
"""
import re, sys, time
import serial

PORT = "/dev/cu.usbserial-0001"
src, name = sys.argv[1], sys.argv[2]

lines = []
for raw in open(src):
    c = raw.split(";", 1)[0].strip()
    if c:
        lines.append(c)

s = serial.Serial(PORT, 250000, timeout=2)
time.sleep(8); s.read(20000)  # board resets on open, let it boot


def send(n, cmd):
    body = f"N{n} {cmd}"
    cs = 0
    for ch in body.encode():
        cs ^= ch
    s.write(f"{body}*{cs}\n".encode())


def wait_ok():
    """Return None on ok, or the line number the printer asks to resend."""
    t0 = time.time()
    while time.time() - t0 < 30:
        r = s.readline().decode(errors="replace").strip()
        if not r:
            continue
        m = re.match(r"(?:Resend|rs):?\s*N?(\d+)", r)
        if m:
            wait_rest_ok()
            return int(m.group(1))
        if r.startswith("ok"):
            return None
    raise SystemExit("timeout waiting for ok")


def wait_rest_ok():
    t0 = time.time()
    while time.time() - t0 < 5:
        if s.readline().decode(errors="replace").strip().startswith("ok"):
            return


def plain(cmd):
    s.write((cmd + "\n").encode())
    out = []
    t0 = time.time()
    while time.time() - t0 < 15:
        r = s.readline().decode(errors="replace").strip()
        if r:
            out.append(r)
        if r.startswith("ok"):
            break
    return out


print("\n".join(plain("M21")))
print("\n".join(plain("M110 N0")))
send(1, f"M28 {name}")
wait_ok()
seq = [f"M28 {name}"] + lines
n, resends, t0 = 2, 0, time.time()
while n <= len(seq):
    send(n, seq[n - 1])
    r = wait_ok()
    if r is not None:
        resends += 1
        n = r
        continue
    if n % 2000 == 0:
        print(f"{n}/{len(seq)} lines, {time.time() - t0:.0f}s", flush=True)
    n += 1
send(n, "M29")
wait_ok()
print(f"wrote {len(lines)} lines in {time.time() - t0:.0f}s, {resends} resends")
print("\n".join(l for l in plain("M20") if name.split(".")[0].upper() in l.upper()))
s.close()
