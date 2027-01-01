"""The owner works at this computer: checks one at a time, the lowest priority, half of the processor at most, a ceiling on memory.
gentle.py OUT CAP_MB FLOOR_MB name=script|arg|arg ...   Over CAP, or less than FLOOR free in the computer: the check is stopped with all its processes."""
import os
import pathlib
import subprocess
import sys
import time

import psutil

ROOT = str(pathlib.Path(__file__).resolve().parents[2])
out, cap, floor = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
os.makedirs(out, exist_ok=True)
me = psutil.Process(); me.nice(psutil.IDLE_PRIORITY_CLASS)               # what is started from here inherits it
me.cpu_affinity(list(range(max(1, psutil.cpu_count() // 2))))            # and this
log = open(os.path.join(out, "_log.txt"), "a", encoding="utf-8")
def say(t): print(t, flush=True); log.write(t + "\n"); log.flush()
free = lambda: psutil.virtual_memory().available / 2**20
def tree(p):
    try: return [p] + p.children(recursive=True)
    except psutil.Error: return []
def run(name, cmd):
    t0 = time.time()
    while free() < floor + min(1200, cap / 2):
        if time.time() - t0 > 900: say(f"WAIT {name}: only {free():.0f} MB free for 15 min, not started"); return
        time.sleep(5)
    t0 = time.time(); peak = 0; low = free(); why = ""; seen = {}
    f = open(os.path.join(out, name + ".txt"), "w", encoding="utf-8")
    p = psutil.Popen(cmd if cmd[0] == "node" else [sys.executable, "-u", "-X", "utf8", *cmd], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    while p.poll() is None:
        s = 0
        for c in tree(p):
            try:
                s += c.memory_info().private / 2**20
                # The disk at the ordinary priority: lowered, a check stood for minutes at its imports whenever Windows was
                # busy with the disk itself. It reads little; the processor stays at the lowest (set at the start).
                seen.setdefault(c.pid, c)
            except psutil.Error: pass
        peak, low = max(peak, s), min(low, free())
        if s > cap: why = f"over {cap} MB"
        elif free() < floor: why = f"less than {floor} MB free in the computer"
        elif time.time() - t0 > 1800: why = "longer than 30 min"
        if why: break
        time.sleep(1)
    for c in tree(p) + list(seen.values()):
        try:
            if c.is_running(): c.kill()
        except psutil.Error: pass
    f.close()
    txt = open(os.path.join(out, name + ".txt"), encoding="utf-8", errors="replace").read()
    code = p.poll()
    say(f"{'STOP' if why else 'ok  ' if code == 0 and 'WRONG' not in txt else 'BAD '} {name} {time.time() - t0:.0f} s, peak {peak:.0f} MB, least free {low:.0f} MB {why or f'exit {code}'}")
for a in sys.argv[4:]:
    n, c = a.split("=", 1); run(n, c.split("|"))
say("END")
