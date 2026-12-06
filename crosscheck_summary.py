#!/usr/bin/env python3
"""Summarise a crosscheck.sh output directory into crosscheck_summary.md (stdout too)."""
import csv, re, statistics as st, sys
from collections import defaultdict
from pathlib import Path

d = Path(sys.argv[1])
WARMUP = 10_000
out = []
w = out.append


def med(xs):
    return st.median(xs) if xs else float("nan")


# ---- 1. latency next to established tools ------------------------------------------
h = defaultdict(list)
for r in csv.DictReader(open(d / "ipcbench" / "summary.csv")):
    h[(r["transport"], r["wake_mode"])].append(float(r["p50_ns"]))
lm = defaultdict(list)
for line in open(d / "lmbench.txt"):
    m = re.match(r"(.*?):\s*([\d.]+)\s+microseconds", line.strip())
    if m:
        key = "unix" if "AF_UNIX" in m[1] else "tcp" if "TCP" in m[1] else "pipe" if "Pipe" in m[1] else m[1]
        lm[key].append(float(m[2]))
pb = [float(x) for x in re.findall(r"([\d.]+)\s+usecs/op", open(d / "perf_bench_pipe.txt").read())]

w("## 1. Same-CPU round trip: ipcbench next to lmbench and perf bench\n")
w("Both processes pinned to the same isolated CPU. ipcbench: median of 5 runs of its p50 one-way latency, doubled to a round trip. "
  "lmbench: median of 5 runs of its reported round-trip latency. perf bench sched pipe: median of 5 runs of usecs/op (one op = one round trip).\n")
# lmbench reports the median of several batch AVERAGES, so also compare ipcbench's mean.
means = defaultdict(list)
for f in sorted((d / "ipcbench" / "raw").glob("*.csv")):
    vals = [float(r["latency_ns"]) for r in csv.DictReader(open(f))]
    means[f.name.split("_64B")[0]].append(st.mean(vals))
def mean_rtt(key):
    return 2 * med(means[key]) / 1000 if means.get(key) else float("nan")
w("| Mechanism | ipcbench median round trip (µs) | ipcbench mean round trip (µs) | Established tool | Tool round trip (µs) | Difference, mean vs tool |")
w("| --- | --- | --- | --- | --- | --- |")
rows = [("Unix socket, 64 B", h[("uds", "na")], "uds_na", "lmbench lat_unix -m 64", lm["unix"]),
        ("TCP loopback, 64 B", h[("tcp", "na")], "tcp_na", "lmbench lat_tcp -m 64", lm["tcp"])]
for name, hv, key, tool, tv in rows:
    a, m, b = 2 * med(hv) / 1000, mean_rtt(key), med(tv)
    w(f"| {name} | {a:.2f} | {m:.2f} | {tool} | {b:.2f} | {100 * (m - b) / b:+.1f}% |")
w(f"| Shared memory + futex, 64 B | {2 * med(h[('shm', 'futex')]) / 1000:.2f} | {mean_rtt('shm_futex'):.2f} | (no equivalent tool) | | |")
w(f"| Pipe, 1 B (not in ipcbench) | | | lmbench lat_pipe | {med(lm['pipe']):.2f} | |")
w(f"| Pipe (not in ipcbench) | | | perf bench sched pipe | {med(pb):.2f} | |")
w("\nRaw values: " + "; ".join(f"lmbench {k}: {', '.join(f'{x:.3f}' for x in v)}" for k, v in lm.items())
  + f"; perf bench: {', '.join(f'{x:.3f}' for x in pb)}; ipcbench p50 one-way ns: "
  + "; ".join(f"{k[0]}/{k[1]}: {', '.join(f'{x:.0f}' for x in v)}" for k, v in h.items()) + "\n")

# ---- 2. system calls per round trip ------------------------------------------------
self_count = {}
for r in csv.DictReader(open(d / "perfstat_runs" / "run_meta.csv")):
    t = r["transport"] if r["transport"] != "shm" else f"shm-{r['wake_mode']}"
    self_count[(t, r["placement"])] = (float(r["client_syscalls_per_rtt"]), float(r["server_syscalls_per_rtt"]))
iters = WARMUP + 100_000
w("## 2. System calls per round trip, counted from outside\n")
w(f"`perf stat` counts kernel tracepoints for the whole ipcbench process tree (client + server), including start-up, warm-up and calibration; "
  f"the count is divided by {iters:,} round trips (10,000 warm-up + 100,000 timed). ipcbench's own figure is client + server per round trip.\n")
w("| Configuration | ipcbench's own count (client + server) | perf: all syscalls / round trip | perf: futex syscalls / round trip |")
w("| --- | --- | --- | --- |")
for f in sorted(d.glob("perfstat_*.csv")):
    m = re.match(r"perfstat_(.+)_(samecpu|smt|cross)\.csv", f.name)
    t, p = m[1], m[2]
    c = {}
    for line in open(f):
        parts = line.strip().split(",")
        if len(parts) > 2 and parts[0].replace(".", "").isdigit():
            c[parts[2]] = float(parts[0])
    sc = self_count.get((t, p))
    own = f"{sc[0]:.3f} + {sc[1]:.3f} = {sc[0] + sc[1]:.3f}" if sc else "n/a"
    w(f"| {t} {p} | {own} | {c.get('raw_syscalls:sys_enter', float('nan')) / iters:.3f} | {c.get('syscalls:sys_enter_futex', float('nan')) / iters:.3f} |")

w("\n## 3. strace -c (second, independent counter; 20,000 timed + 10,000 warm-up round trips)\n")
w("strace stops the process at every system call, so it changes timing and can change scheduling; it is a check on which calls are made, not on the same-CPU hand-off count.\n")
for f in sorted(d.glob("strace_*.txt")):
    w(f"### {f.stem.replace('strace_', '')}\n\n```")
    lines = [l.rstrip() for l in open(f) if l.strip()]
    w("\n".join(lines[:12]))
    w("```\n")

text = "\n".join(out)
(d / "crosscheck_summary.md").write_text("# Cross-check summary\n\n" + text + "\n")
print(text)
