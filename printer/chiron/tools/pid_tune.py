import serial, time, sys
log = open(sys.argv[1], "w")
def w(x): log.write(x); log.flush()
s = serial.Serial("/dev/cu.usbserial-0001", 250000, timeout=1)
try:
    time.sleep(8); s.read(20000)
    def send(c): w(f"\n>>> {c}\n"); s.write((c+"\n").encode())
    send("M106 S255")           # part fan on, like printing
    time.sleep(1)
    send("M303 E0 S200 C8 U1")  # hotend autotune, apply result
    t0 = time.time(); buf = ""
    while time.time() - t0 < 900:
        line = s.readline().decode(errors="replace")
        if line: w(line); buf += line
        if "finished" in line.lower() or "failed" in line.lower() or "error" in line.lower():
            break
    time.sleep(2); w(s.read(5000).decode(errors="replace"))
    if "finished" in buf.lower():
        send("M500"); time.sleep(2); w(s.read(5000).decode(errors="replace"))
        send("M503"); time.sleep(3); w(s.read(20000).decode(errors="replace"))
finally:
    s.write(b"M104 S0\nM106 S0\n"); time.sleep(1)   # heater and fan off no matter what
    w("\n>>> M104 S0 / M106 S0 sent\n"); s.close()
