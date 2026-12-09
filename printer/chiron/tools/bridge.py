"""Keep one serial session open to the Chiron (opening the port resets the board).
Append G-code lines to CMD; each is sent after the previous got its 'ok'. All traffic goes to LOG.
Write the line STOP to CMD to close the port."""
import serial, time, sys
PORT, CMD, LOG = "/dev/cu.usbserial-0001", sys.argv[1], sys.argv[2]
s = serial.Serial(PORT, 250000, timeout=0.5)
log = open(LOG, "a", buffering=1)
def w(t): log.write(time.strftime("%H:%M:%S ") + t + "\n")
w("open, waiting for boot"); time.sleep(8); s.read(20000); w("ready")
open(CMD, "a").close(); pos = 0
while True:
    with open(CMD) as f: f.seek(pos); lines = f.readlines(); pos = f.tell()
    for line in lines:
        c = line.strip()
        if not c: continue
        if c == "STOP": w("closing"); s.close(); sys.exit(0)
        w(">> " + c); s.write((c + "\n").encode())
        t0 = time.time()
        while time.time() - t0 < 900:
            r = s.readline().decode(errors="replace").strip()
            if not r: continue
            if not r.startswith("busy"): w(r)
            if r.startswith("ok"): break
        else: w("!! timeout on " + c)
    time.sleep(0.3)
