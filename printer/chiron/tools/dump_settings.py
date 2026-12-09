import serial, time, sys
s = serial.Serial("/dev/cu.usbserial-0001", 250000, timeout=1)
time.sleep(8); s.read(20000)  # let it finish booting
def cmd(c, wait=3):
    s.reset_input_buffer(); s.write((c+"\n").encode()); time.sleep(wait)
    return s.read(20000).decode(errors="replace")
out = "### M115\n" + cmd("M115") + "\n### M503\n" + cmd("M503", 4)
s.close()
open(sys.argv[1], "w").write(out)
