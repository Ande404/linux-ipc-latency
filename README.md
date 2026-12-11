<p align="center">
  <img src="assets/banner.png" alt="advanced-os-ipc-benchmark: Measure. Compare. Understand." width="100%">
</p>

# ipcbench: IPC latency on Linux, measured on bare metal

[![build](https://github.com/Ande404/advanced-os-ipc-benchmark/actions/workflows/build.yml/badge.svg)](https://github.com/Ande404/advanced-os-ipc-benchmark/actions/workflows/build.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

How long does it take one Linux process to pass a message to another? `ipcbench`
measures it for four mechanisms, each of which leaves one more layer of the kernel
out of the path:

- **TCP over loopback:** the full network stack.
- **Unix-domain socket:** the socket layer, without network protocols.
- **Shared memory + futex:** the kernel only puts the receiver to sleep and wakes it.
- **Shared memory + busy-polling:** no kernel at all; the receiver spins on memory.

Each is measured at six payload sizes (64 B to 64 KiB) and three CPU placements
(same logical CPU, two SMT siblings of one core, two separate cores).

The question behind it comes from operating-system design. Microkernels such as
Mach, L4 and seL4 run system services as separate processes, so their performance
rests on the cost of passing messages between processes. In the early 1990s Mach's
message passing was slow enough to make microkernels look impractical, and L4 then
showed that the cost was in Mach's implementation. This harness asks what the same
operation costs on a modern Linux kernel and modern hardware, in the same units
those papers used.

It is the Linux measurement part of a group research project, "Microkernels vs.
Monolithic Kernels: Has the IPC Performance Tradeoff Changed?" (ECE/CIS 578,
Advanced Operating Systems, University of Michigan–Dearborn). The Mach, L4 and seL4
figures it is compared with come from the published papers, not from this
repository.

## Results

Measured on an AWS `m5zn.metal` instance (bare-metal Intel Xeon, Cascade Lake,
fixed at 3.78 GHz, Linux 6.18) with the benchmark CPUs isolated from the rest of
the system. Every number is the median of 5 separate runs of 100,000 round trips.
Latency is one-way, computed as round-trip time ÷ 2.

![Median one-way latency against payload size, for each mechanism and CPU placement](results/20261023-172727_mitigations-auto_isolated/plots/latency_vs_payload.png)

**A 64-byte message, median one-way latency:**

| Mechanism | Same CPU | SMT siblings | Separate cores |
| --- | ---: | ---: | ---: |
| TCP loopback | 3,662 ns | 5,341 ns | 5,746 ns |
| Unix socket | 2,312 ns | 2,683 ns | 2,806 ns |
| Shared memory + futex | 1,278 ns | 2,352 ns | 2,770 ns |
| Shared memory + busy-poll | not run[^spin] | **32 ns** | **162 ns** |

[^spin]: A spinning receiver never gives up the CPU, so on a single CPU its peer
    only runs when the scheduler preempts it. That would measure the time slice,
    not IPC, so `ipcbench` refuses the combination.

What the data shows:

- **Without the kernel vs through it.** Leaving the kernel out costs 32–162 ns
  (119–612 cycles). Every path through the kernel costs 1.3–5.7 µs (4,800–21,700
  cycles). Across cores, busy-polling is about 35× faster than TCP.
- **The cheapest kernel path** is a futex hand-off on one CPU: 1,278 ns, or about
  4,800 cycles. For comparison, L4-family kernels pass a message in a few hundred
  cycles (seL4: about 300 on a 2013 Intel Core i7), and Mach needed several
  thousand.
- **More cores don't help kernel IPC.** A futex hand-off takes 1.3 µs on one CPU and
  2.8 µs across cores, because the other core has to be signalled and woken first.
- **Security mitigations cost 10–14% of same-CPU kernel IPC.** Booting the same
  machine with `mitigations=off` made TCP, Unix sockets and futex 10–14% faster
  (futex: 1,278 → 1,142 ns). Busy-polling, which never enters the kernel, stayed at
  32 ns.
- **The results are stable.** For every kernel path and payload size, the five runs'
  medians differ by under 5% (typically about 1%). A re-run of the same-CPU cases on
  a fresh instance six weeks later matched within 2%.

All numbers are in
[`results/20261023-172727_mitigations-auto_isolated/summary.csv`](results/20261023-172727_mitigations-auto_isolated/summary.csv)
and, for the mitigations comparison,
[`results/20261023-174843_mitigations-off_isolated/summary.csv`](results/20261023-174843_mitigations-off_isolated/summary.csv).

### How far to trust them

The harness was checked against tools that share none of its code, on the same kind
of machine (details in [Cross-check against established tools](#cross-check-against-established-tools)):

- **Latency.** On the same CPU, its average round trip is within 5–7% of lmbench's
  `lat_unix` and `lat_tcp`, and it is the lower of the two, so it adds no hidden
  cost.
- **System calls.** The kernel's own tracepoints, counted with `perf stat` from
  outside the process, match the per-round-trip counts `ipcbench` reports in all 11
  configurations.
- **Correctness.** Before any timing, every configuration runs with `--verify`, which
  compares every byte of every echoed message. CI repeats it for a subset of
  configurations on every push.

Most of the rest of this file explains what is measured, what is assumed, and what
would make the numbers wrong.

## How this was built

I designed the experiment and the checks described here. I also ran the bare-metal
measurements on AWS and analysed the results. The code (the C harness and the
scripts) was written with an AI coding assistant, working to that design, and I am
reviewing it by hand. Because of that, its results were cross-checked against
independent tools (above) before any number was reported.

## Repository layout

| Path | What it is |
| --- | --- |
| `main.c` | command line, process setup, **the measurement loop** (`client_loop`), statistics, output |
| `sock.c` | TCP-loopback and Unix-socket transports (short-read handling, `TCP_NODELAY`) |
| `shm.c` | shared-memory SPSC ring, futex and busy-poll wakeup; **memory-ordering argument at the top** |
| `topo.c` | CPU topology from `/sys/devices/system/cpu`, choice of CPU pairs |
| `timing.c` | clock overhead, measured CPU frequency |
| `virt.c` | hypervisor detection |
| `ipcbench.h` | shared declarations |
| `Makefile` | build; its header explains what `-O2` can and cannot do to the loop |
| `run_all.sh` | environment capture, precondition checks, correctness pass, full sweep |
| `plot.py` | the three figures |
| `crosscheck.sh`, `crosscheck_summary.py` | the cross-check against lmbench, `perf bench` and external system-call counts |
| `results/20261023-172727_mitigations-auto_isolated/` | **main dataset** (default security mitigations) |
| `results/20261023-174843_mitigations-off_isolated/` | same machine, booted with `mitigations=off` |
| `results/20261206-182650_crosscheck/` | the cross-check run; its README explains every number |
| `results/test-vm-not-for-reporting/` | debugging runs on a cloud VM, kept because they show the VM penalty. **Not reportable.** |

Each results folder contains `summary.csv` (percentiles per run), `run_meta.csv`
(CPUs, clock speeds and system calls per run), `env.txt` (everything about the
machine), `plots/` and logs. [Output](#output) describes every file and column.

### Raw samples

The per-sample CSVs (100,000 rows per run, about 890 MB in all) are not in git. They
are attached to the release
[`data-2026-10-23`](https://github.com/Ande404/advanced-os-ipc-benchmark/releases/tag/data-2026-10-23),
with checksums. You only need them for the CDF plot or new analysis of individual
samples. From the repository root:

```sh
gh release download data-2026-10-23 --repo Ande404/advanced-os-ipc-benchmark
shasum -a 256 -c SHA256SUMS
for f in raw-*.tar.xz; do tar xJf "$f"; done    # restores results/*/raw/
```

### Rules for quoting the numbers

- **Latency is one-way, computed as round-trip time ÷ 2.** Each figure is the median
  across 5 separate runs of 100,000 round trips.
- **p99 and above are percentiles of RTT/2.** Don't call them "one-way p99"; see
  [Assumptions](#assumptions).
- **Only the two bare-metal folders are reportable.**
- **Take L4 and Mach figures from their papers.** Nothing here measured them.

## Build and run

Linux, GCC, glibc. **Reported numbers come from x86-64 on bare metal.** AArch64 is
supported for development, for example in a Linux VM on an Apple Silicon Mac (see
[Developing in an ARM64 VM](#developing-in-an-arm64-vm)). Plotting needs Python 3
with matplotlib and numpy.

```sh
make                                   # gcc -std=c11 -O2 -Wall -Wextra

./ipcbench --virt                      # bare metal?  must say "virtualization none"
./ipcbench --topo                      # topology, and the CPUs each placement will use
./ipcbench -t shm -w futex -s 64 -p cross --verify      # byte-for-byte correctness check
./ipcbench -t uds -s 64 -p samecpu -o /tmp/try          # one timed run
```

Prepare the machine, then run the sweep as root. Root is needed for `mlockall` and
for holding C-states off.

```sh
sudo cpupower frequency-set -g performance   # or: echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
echo 1 | sudo tee /sys/devices/system/cpu/intel_pstate/no_turbo   # Intel with intel_pstate
echo 0 | sudo tee /sys/devices/system/cpu/cpufreq/boost            # AMD, or acpi-cpufreq
# Close browsers, IDEs and background jobs.  Plug a laptop in.

make && sudo ./run_all.sh              # -> results/<timestamp>_<boot profile>/
python3 plot.py results/<run>          # -> results/<run>/plots/*.pdf, *.png
```

`run_all.sh` options (environment variables): `REPS=5`; `STRICT=1` aborts on any
failed precondition instead of warning; `KEEP_CSTATES=1` leaves C-states enabled
(see [C-states](#c-states)).

A full sweep is 66 configurations × 5 repetitions = 330 runs. It takes roughly
10–30 minutes, and the raw CSVs take about 450 MB.

### Running on AWS

- **Use a `.metal` instance** (for example `c6i.metal`). Every other EC2 instance
  type is a virtual machine on the Nitro hypervisor. `ipcbench` detects that and
  marks every run as not reportable.
- **Many `.metal` types have two sockets.** The harness keeps both processes and the
  shared ring on one socket: it picks CPUs in one package and pins itself before
  allocating, so first-touch memory lands on that socket's NUMA node. `env.txt`
  records the NUMA nodes.
- **Boot parameters need a reboot, and a `.metal` reboot takes several minutes.**
  These instances are also large and bill by the hour, so plan the steps before
  starting and stop the instance when done.
- **Time and cost.** On `m5zn.metal` the whole procedure, including two slow
  reboots, took about 45 minutes and cost about $3.
- **Sequence:**
  1. Boot with defaults and run `./ipcbench --topo` to get the CPUs to isolate.
  2. Set the isolation parameters and reboot. Run the baseline sweep.
  3. Add `mitigations=off` and reboot. Run the comparison sweep.

  See [Boot configuration](#boot-configuration).

## Methodology

### One sample

```
client (parent, pinned)                         server (child, pinned)
  write iteration stamp into payload
  t0 = clock_gettime(CLOCK_MONOTONIC)
  send N bytes  ─────────────────────────────▶  receive N bytes
                                                send the same N bytes back
  receive N bytes ◀─────────────────────────────
  t1 = clock_gettime(CLOCK_MONOTONIC)
  rtt[i] = t1 - t0
  check the echoed stamp (abort the run on mismatch)
```

The reported latency is **RTT / 2**. The client and server are separate processes
created with `fork()`, so on a shared CPU every handoff includes an address-space
switch.

Nothing else happens between `t0` and `t1`: no allocation, no I/O, and no system
calls except the transport's own. Every page the loop touches is faulted in
beforehand: buffers are written with a non-zero byte, the rings are populated, and
`mlockall()` is attempted. The payload is stamped before `t0` and checked after `t1`.

### Transports

| `-t` / `-w` | One message, sender side | How the receiver waits |
|---|---|---|
| `tcp` / `na` | `send()` on a loopback TCP socket, `TCP_NODELAY` set and read back | blocked in `recv()` |
| `uds` / `na` | `send()` on an `AF_UNIX` `SOCK_STREAM` socket (abstract namespace) | blocked in `recv()` |
| `shm` / `futex` | `memcpy` into the ring, release-store `tail`, `FUTEX_WAKE` if the receiver flagged it is sleeping | `FUTEX_WAIT` on `tail`; never spins |
| `shm` / `busypoll` | `memcpy` into the ring, release-store `tail` | spins on `tail` with `pause` (x86) / `isb` (arm64); no system calls |

Every transport moves the payload from the sender's private buffer into an
intermediate (a kernel socket buffer or the shared ring), then into the receiver's
private buffer. That is **two copies per direction in all cases**, so differences
between transports are not caused by copy count.

Sockets loop on `send()`/`recv()` until exactly N bytes have moved. A short read is
never counted as a whole message. The `shm` ring holds 128 KiB per direction. Its
producer-written index (`tail`) and its consumer-written index (`head`, plus the
futex `sleeping` flag) sit 128 bytes apart. The memory-ordering argument, including
why the futex handshake needs `seq_cst` fences, is the comment at the top of
`shm.c`. Futexes are shared, not `FUTEX_PRIVATE_FLAG`, because private futexes are
keyed on the address space and would not match across processes.

The arm64 spin hint is `isb`, not `yield`. `yield` is a hint for hardware
multithreading and runs as a no-op on cores without SMT (Apple's and Graviton's
among them), so the loop would hammer the cache line at full speed. `isb` gives the
short pipeline stall that `pause` gives on x86.

### CPU placement

| `-p` | Client and server on | Kernel involvement in a handoff |
|---|---|---|
| `samecpu` | the same logical CPU | context switch every one-way trip (the classic microkernel IPC case) |
| `smt` | two SMT siblings of one physical core | cross-CPU wakeup, shared L1/L2 |
| `cross` | two physical cores in one package, sharing the last-level cache if possible | cross-CPU wakeup, cache-line transfers between cores |

`shm`/`busypoll` is not run on `samecpu`. A spinning process never blocks, so its
peer runs only when the scheduler preempts the spinner. That measures the time
slice, not IPC. `ipcbench` refuses that combination.

CPUs are chosen from sysfs, never from assumed numbering:

- **Physical core.** Two CPUs are on the same core if they appear in each other's
  `topology/core_cpus_list` (or `thread_siblings_list` on older kernels).
- **Package.** `topology/physical_package_id`.
- **Last-level cache.** `shared_cpu_list` of the highest cache level.
- **Eligible CPUs.** Online and in the process's affinity mask, or, when the kernel
  was booted with `isolcpus=`, the isolated CPUs. `isolcpus` removes them from
  every task's default affinity. Further limited to P-cores on Intel hybrid parts,
  and to the largest `cpu_capacity` on big.LITTLE.
- **Client CPU.** The first eligible core that is not CPU 0's core. CPU 0 usually
  carries extra interrupts. The client uses the same CPU in all three placements.
- **Overrides.** `--cpus A,B` chooses explicitly. The pair is checked against the
  claimed placement.

`run_meta.csv` records the CPUs and whether they share the LLC for every run.

### Timing

`clock_gettime(CLOCK_MONOTONIC)`. With the `tsc` (x86) or `arch_sys_counter`
(arm64) clocksource, this is a vDSO read and does not enter the kernel. `ipcbench`
warns if the clocksource is not vDSO-capable, and `run_all.sh` warns too.

The clock's own cost is measured, not subtracted:

- `timer_overhead.txt` has the distribution of 1,000,000 back-to-back clock-read
  deltas.
- `run_meta.csv` has `timer_min_ns` and `timer_p50_ns` from 100,000 deltas taken
  just before each run.

Each RTT contains about one clock read's worth of overhead, so each RTT/2 contains
about half of one. Quote that figure next to any number below about 1 µs.

On arm64, the clock's real resolution is the generic-timer frequency, which
`timer_overhead.txt` reports as `counter_hz`. `clock_getres()` hides this.

### Warm-up, sample size, repetitions

- **Warm-up.** 10,000 round trips are discarded. This also covers process start,
  first-touch effects in the kernel, and the server finishing its frequency
  calibration.
- **Sample size.** 100,000 round trips are recorded per run and stored individually.
- **Repetitions.** Each configuration runs 5 times, each time as a separate
  `ipcbench` invocation with new processes and a new socket or ring.
- **Order.** `run_all.sh` runs the repetitions in rounds. Each round visits every
  configuration once in a fresh random order (`run_order.txt`), so slow drift
  (temperature, background work) is spread across configurations instead of
  landing on one.

### Statistics

**Percentiles, never means.** They are nearest-rank:
p<sub>q</sub> = the ⌈q·n⌉-th smallest sample, computed in integer arithmetic so there
are no floating-point off-by-one ranks. With n = 100,000, p99.9 is the 99,900th
smallest sample and p99.99 is the 99,990th. **p99.99 therefore rests on the 10
slowest samples, and max on one.** Read them through the run-to-run spread, not as
precise values.

RTT is an integer number of nanoseconds, so RTT/2 is exact to one decimal place and
the raw files lose nothing: RTT = 2 × `latency_ns`.

### Correctness checks

- **Correctness pass.** `run_all.sh` runs every configuration with `--verify` before
  measuring anything. `--verify` fills every byte of every payload with a pattern
  unique to that iteration and compares every echoed byte. Any failure stops the
  sweep.
- **Stamp check in timed runs.** The iteration number goes in the first and last 8
  bytes of each payload and is checked after every round trip, outside the timed
  region. The receive buffer still holds the previous iteration's stamp, so a short
  read or a misframed message is caught. A mismatch aborts the run, and no output is
  written.
- **`TCP_NODELAY`** is read back with `getsockopt` after it is set.
- **The ring checks it is never full.** Only one message is ever in flight per
  direction, so a full ring would mean the protocol is broken.
- **The server's exit status is checked.** Its results are discarded unless it
  exited cleanly.
- **`client_syscalls_per_rtt`** in `run_meta.csv` counts the system calls the
  transport actually made per round trip. It should be exactly 0 for busy-poll and
  2.00 for sockets (one `send`, one `recv`). It rises above 2 only when a read returns
  part of a message (on loopback even 64 KiB normally arrives in one read). For futex it is 2 across CPUs (one wake, one wait).
  On `samecpu` it is close to 1, because the woken process preempts the waker at
  once, so the reply is usually already there when the waker checks for it.

### Cycle normalization

Liedtke and the Mach-era papers report cycles. `ipcbench` reports `p50_cycles` and
`p99_cycles` alongside nanoseconds, computed as `latency_ns × MHz / 1000`.

**MHz is the measured core clock, not a nominal figure.** Each process times a
chain of dependent register `add` instructions with `CLOCK_MONOTONIC`. The add
latency is one cycle on every current x86-64 and AArch64 core, so adds per
nanosecond is the core clock. This runs on each pinned CPU before and after the
measurement loop, and the summary uses the client CPU's mean. `run_meta.csv`
records all four values plus what cpufreq reported.

The four calibrations never overlap each other or a running peer. On SMT siblings
two calibration loops slow each other down by about 10%, which would look like a
frequency change. The order is:

1. the client, before `fork()`;
2. the server, while the client sleeps;
3. the measurement loop;
4. the server, while the client waits in `waitpid`;
5. the client, after the server has exited.

> **The cycle columns are valid only at a fixed core frequency**: `performance`
> governor and turbo/boost disabled. `run_all.sh` checks both. Because those
> settings are only proxies (HWP can still move the clock), it also measures the
> clock 5 times per CPU and warns if the samples differ by more than 1%.
> `ipcbench` warns if a run's before/after clocks differ by more than 1%.

Even at a fixed frequency, cycles are exact only for work clocked by the core. The
uncore (inter-core interconnect, LLC, memory) runs on its own clock. The cross-core
and large-payload results therefore contain a component that does not scale with
the core clock, so their "cycles" are a conversion, not a count.

### C-states

When a receiver blocks (futex, sockets), its CPU goes idle. Waking a CPU from a deep
C-state takes tens of microseconds, and that time would be charged to the IPC
mechanism.

By default `run_all.sh` holds a PM QoS request of 0 µs on `/dev/cpu_dma_latency`
for the whole sweep, so idle CPUs poll instead of sleeping. This makes the blocking
transports look better than they would on a default-configured machine. It is the
right setting for measuring the mechanism, and it must be disclosed.
`KEEP_CSTATES=1` turns it off, for example to produce a second, "default
configuration" dataset. `env.txt` records which setting was used and each benchmark
CPU's idle states.

`run_all.sh` checks that the request actually works, using each benchmark CPU's
idle-state entry counters (`cpuidle/state*/usage`). It checks over a 3-second idle
window before the sweep and over the whole sweep. While the request holds latency
at 0, only POLL (exit latency 0) should be entered. Any entry into a state with
non-zero exit latency produces a warning naming the state and count, and points to
the boot-time fallback described below.

### Virtualization

At startup, `ipcbench` asks three detectors whether a hypervisor is present:

- the x86 CPUID hypervisor bit (with the vendor signature from leaf `0x40000000`);
- `/sys/hypervisor/type`;
- `systemd-detect-virt --vm`.

Any positive answer prints a banner saying the results are **not suitable for
reporting**. That answer is written into the `virtualization` column of every
`summary.csv` row and into `env.txt`. `run_all.sh` repeats the banner once at the
top. There is one exception: some systemd versions report `amazon` on EC2
bare-metal instances because of their DMI tables. When CPUID shows no hypervisor,
that report is overruled. On arm64, if neither systemd nor `/sys/hypervisor` is
available, the verdict is `unknown`, which also warns. `./ipcbench --virt` shows
every detector's raw answer.

## Boot configuration

Three kinds of kernel parameter matter. `run_all.sh` reads each from
`/proc/cmdline`, checks whether it is in effect, and records it in `env.txt`. It
also names the output directory after the configuration, for example
`results/20261022-153000_mitigations-off_isolated`, so sweeps under different
configurations stay apart.

**CPU isolation** (for the reported sweep). Without it, pinned CPUs still take
device interrupts and stray tasks, and that is what inflates p99 and above. Run `./ipcbench --topo` *before* isolating anything. Its
`suggested_isolation` line lists every logical CPU of the cores the placements use,
including SMT siblings, and `suggested_housekeeping` lists the rest. Then boot with:

```
isolcpus=domain,managed_irq,<suggested_isolation> rcu_nocbs=<suggested_isolation>
irqaffinity=<suggested_housekeeping>
```

After that reboot, `ipcbench` picks its CPUs from the isolated set. `run_all.sh`
warns if any benchmark CPU is not in `/sys/devices/system/cpu/isolated`, and prints
the exact parameters.

**`nohz_full=` is deliberately left out.** It would also stop the scheduler tick,
but it does so by turning on context tracking. The kernel documentation notes that
this makes every user/kernel transition more expensive, which is the cost this
benchmark studies.

The test VM (c6i.xlarge, kernel 6.18) showed a slowdown consistent with that. One
sweep was run without isolation and one with `isolcpus`, `rcu_nocbs`,
`irqaffinity` and `nohz_full`. With the full isolation set, medians rose:

- **Same CPU:** futex 1075 → 1205 ns (+12%), Unix socket 1790 → 2058 ns (+15%), TCP
  2883 → 3114 ns (+8%); one-way, 64 B.
- **SMT siblings:** futex +10%, TCP +6%.
- **Busy-poll:** unchanged, as expected, since it makes no system calls.

That comparison changed four parameters at once, with one repetition each, on a VM.
So attributing the slowdown to `nohz_full` alone is a plausible hypothesis, not a
measurement. Without `nohz_full` the tick remains: one short interrupt every 1–10
ms (`CONFIG_HZ` is in `env.txt`). It shows in p99.9 and above and is counted
as `LOC` in `env.txt`. If you add `nohz_full` anyway, the output directory gets a
`_nohzfull` suffix and `run_all.sh` reminds you to disclose it.

`run_all.sh` also records, in `env.txt`, how many interrupts of each kind landed on
each benchmark CPU during the sweep. Read them in two groups:

- **The benchmark's own.** `CAL` (function-call IPIs) and `RES` (reschedule IPIs)
  are mostly how one CPU wakes a process on another. Millions of them are expected,
  and they are part of what is being measured. With `nohz_full`, `IWI` (irq-work
  IPIs) also appear, from re-arming the tick as tasks wake.
- **Interference.** `LOC` (the scheduler tick) and the numbered device IRQs.
  Device IRQs should be absent in an isolated sweep, which is the evidence that
  isolation worked. `LOC` stays at roughly `CONFIG_HZ` per second of busy time.

Limits:

- The scheduler tick still runs (see above).
- Per-CPU kernel threads still run occasionally.

**`mitigations=off`** (for the security-overhead comparison). Run one sweep with
the default mitigations and one with `mitigations=off`. Use the same instance, the
same isolation, and change nothing else. The two directories are named
`mitigations-auto…` and `mitigations-off…`. `env.txt` lists
`/sys/devices/system/cpu/vulnerabilities/*` for each, and `run_all.sh` prints how
many still report an active mitigation. Some are fixed in hardware or microcode and
cannot be turned off.

**Idle-state fallback** (only if `run_all.sh` reports that the PM QoS request was
insufficient):

- `intel_idle.max_cstate=1 processor.max_cstate=1`: Intel and acpi_idle (AMD). This
  still permits C1, whose exit latency is about 1–2 µs.
- `idle=poll`: removes idle states entirely. Idle CPUs spin, which costs power and
  heat.

Setting the parameters:

```sh
# Amazon Linux 2023, RHEL, Fedora
sudo grubby --update-kernel=ALL --args="isolcpus=domain,managed_irq,2,4,50,52 rcu_nocbs=2,4,50,52 irqaffinity=0-1,3,5-49,51,53-95"
sudo grubby --update-kernel=ALL --args="mitigations=off"          # comparison sweep only
sudo grubby --update-kernel=ALL --remove-args="mitigations=off"   # back to baseline

# Ubuntu / Debian: edit GRUB_CMDLINE_LINUX_DEFAULT in /etc/default/grub, then
sudo update-grub

sudo reboot
cat /proc/cmdline                      # confirm after the reboot
```

The CPU numbers above are only an example. Use your own `--topo` output.

## Assumptions

1. **One-way latency = RTT / 2.** This assumes the two directions cost the same. The
   echo is the same code path in reverse, but the server does slightly less work
   than the client: no clock reads, no stamping.
2. **RTT/2 percentiles are not one-way percentiles.** Halving is monotone, so the
   median of RTT/2 is the median RTT halved. But a slow event on one leg of a round
   trip shows up halved, and the tail of a sum of two legs is not the tail of one
   leg. Present p99 and above as percentiles of RTT/2 (or of RTT), and do not call
   them "one-way p99".
3. **The clock's overhead is included in every sample**; see [Timing](#timing).
4. **Unloaded latency.** One message is in flight; the next starts only after the
   previous one returns. This is the cost of one isolated operation, not latency
   under load and not throughput. Coordinated omission therefore does not apply,
   because nothing claims a request rate.
5. **The cycle columns assume a fixed core frequency**; see above.

## Developing in an ARM64 VM

The harness builds and runs on AArch64 Linux, for example in UTM, Parallels or
VMware on an Apple Silicon Mac. Use the VM to check correctness (`--verify`), the
sweep mechanics and the plots, not to produce numbers. Expect:

- **The virtualization banner on every run.**
- **No `smt` placement.** Apple cores have no SMT.
- **Governor and turbo warnings.** The VM has no cpufreq driver.
- **`llc_shared` of -1** where the VM exposes no cache information.
- **`counter_hz 24000000` in `timer_overhead.txt`.** The clock ticks every ~42 ns,
  so busy-poll numbers there are quantization noise.
- **Unstable measured clocks.** macOS moves vCPUs between performance and
  efficiency cores.

## Output

Everything goes to `results/<timestamp>_<boot profile>/`.

**`raw/<transport>_<wake>_<payload>B_<placement>_rep<N>.csv`**: one row per recorded
round trip, in the order measured (warm-up excluded). Existing files are never
overwritten.

| column | meaning |
|---|---|
| `iteration` | 0 … 99,999 |
| `latency_ns` | RTT/2 for that round trip, ns (exact; one decimal) |

**`summary.csv`**: one row per run.

| column | meaning |
|---|---|
| `transport` | `tcp`, `uds`, `shm` |
| `wake_mode` | `futex` or `busypoll` for shm; `na` for sockets (they block in the kernel) |
| `payload_bytes` | message size, each direction |
| `placement` | `samecpu`, `smt`, `cross` |
| `rep` | repetition, 1…5 |
| `samples` | recorded round trips (100,000) |
| `min_ns` … `max_ns` | min, p50, p90, p99, p99.9 (`p999`), p99.99 (`p9999`), max of RTT/2, ns |
| `p50_cycles`, `p99_cycles` | p50 and p99 × measured client-CPU MHz / 1000 |
| `virtualization` | `none` on bare metal; otherwise what was detected (`kvm`, `amazon`, `apple`, `cpuid-KVMKVMKVM`, …) or `unknown`. **Report only `none` rows.** |

**`run_meta.csv`**: one row per run, with the same five key columns.

| column | meaning |
|---|---|
| `client_cpu`, `server_cpu` | logical CPUs used |
| `llc_shared` | 1/0 whether they share the last-level cache, -1 unknown |
| `client_mhz_before/after`, `server_mhz_before/after` | measured core clock around the loop |
| `sysfs_client_mhz` | what cpufreq reported after the loop (-1 if none) |
| `timer_min_ns`, `timer_p50_ns` | clock-read overhead just before the run |
| `clocksource` | kernel clocksource during the run |
| `client_mlock`, `server_mlock` | whether `mlockall` succeeded |
| `client_syscalls_per_rtt`, `server_syscalls_per_rtt` | transport system calls per round trip, averaged over warm-up and recorded iterations |

**Other files**

| file | contents |
|---|---|
| `env.txt` | `uname -a`, kernel command line and the boot parameters above, virtualization (every detector), CPU model, `lscpu`, topology, isolated / `nohz_full` CPUs, SMT state, governors, frequency limits, turbo/boost, C-states and PM QoS, clocksource, `vulnerabilities/*`, kernel `HZ`/preemption config, glibc, compiler version and flags, socket buffer sysctls, THP, memlock limit, load and top processes at start, measured clocks at start and end, **idle-state entries and interrupts per benchmark CPU during the sweep** |
| `warnings.txt` | every precondition that failed |
| `topology.txt` | `ipcbench --topo` |
| `timer_overhead.txt` | clock-read overhead distribution |
| `verify.txt` | the correctness pass |
| `run_order.txt` | the order runs were executed in |
| `ipcbench.log` | per-run one-line summaries and any warnings (for example clock drift) |

## Compiler optimization

Built with `-O2 -Wall -Wextra`. The `Makefile` header covers this in detail; in
brief:

- The timed region sits between two opaque `clock_gettime` calls.
- The transport operations are system calls or C11 atomics on shared memory,
  reached through a function pointer.
- Every RTT is stored and later used, and every echo is checked, so nothing inside
  the region is dead.

Two real `-O2` hazards are handled explicitly:

- GCC turns `malloc` + `memset(0)` into `calloc`, which would silently skip
  prefaulting.
- A C loop of additions would be folded away, so the frequency-calibration chain is
  `asm volatile`.

The x86-64 disassembly of the loop shows, in order: the stamp stores, `clock_gettime`, two
indirect calls, `clock_gettime`, the store to `rtt[i]`, and the stamp comparison.

## Known limitations

- **Unloaded, single-pair latency only.** There is no throughput, no contention, and
  no many-to-one server.
- **One machine, kernel, and configuration.** The numbers depend on the kernel
  version (scheduler: CFS before 6.6, EEVDF after), the CPU microarchitecture
  (`PAUSE` takes about 140 cycles on Skylake-derived Intel cores versus about 10
  on earlier ones),
  and the speculative-execution mitigations in `env.txt`. KPTI in particular makes
  every kernel entry and exit more expensive.
- **Isolation is never total.** Without `isolcpus=`, device interrupts, stray
  tasks and kernel threads run on the benchmark CPUs. With it, the scheduler tick
  (kept on purpose, since `nohz_full` would slow every system call) and per-CPU
  kernel threads still do. These mainly affect p99.9 and above. `env.txt` has the
  interrupt counts.
- **TCP over loopback** normally does the receiver's protocol processing in softirq
  context on the *sender's* CPU. "Placement" therefore means something different for
  TCP than for the other transports.
- **The shm ring is this harness's own.** It is not a production IPC library, and
  busy-poll dedicates a spinning core to the receiver.
- **Processes, not threads.** The `samecpu` numbers include an address-space switch.
  Threads would avoid it.
- **C-states are limited and frequency is fixed** (by default). Both make the
  numbers better than a stock machine's, especially for blocking transports across
  cores.
- **Under a hypervisor**, "physical core" and pinning refer to vCPUs. Such runs
  are detected and marked, and are not for reporting.

## What would invalidate the results

Check these before trusting a sweep:

- `warnings.txt` is non-empty and the issue is not disclosed.
- Any `summary.csv` row has `virtualization` other than `none`.
- `env.txt` shows entries into idle states with non-zero exit latency during the
  sweep. Blocking-transport results then include C-state wakeups.
- `env.txt` shows benchmark CPUs taking device interrupts (numbered IRQs) in a sweep
  reported as isolated.
- `timer_p50_ns` is far above about 30 ns. The clock is probably a system call: check
  `clocksource` in `run_meta.csv`.
- The clocks in `run_meta.csv` differ between before and after, or between client and
  server, by more than about 1%. The cycle columns are then wrong. Check
  `ipcbench.log` for drift warnings.
- `client_syscalls_per_rtt` is not what the transport implies: 0 for busy-poll, 2.00
  for small socket messages.
- `client_mlock` is 0 and the earliest recorded iterations look slower than later
  ones.
- The run-to-run spread of p50 for one configuration exceeds a few percent. Something
  else was running.
- Any TCP latency is near **40 ms**. That is the Nagle / delayed-ACK signature (the
  harness aborts if `TCP_NODELAY` is not set, so this would point to something else).
- `cross` busy-poll is about as fast as `smt` busy-poll. The two CPUs are probably not
  on different physical cores (check `topology.txt`; under a VM this is expected).
- The machine was a VM, a laptop on battery, or busy, and this is not disclosed.

## Checking it yourself

```sh
./ipcbench --virt                                              # every detector's answer
./ipcbench -t uds -s 64 -p cross --verify                      # data really moves
strace -f -c ./ipcbench -t uds -s 64 -p cross -n 1000 -o /tmp/s  # syscall mix (strace slows it; counts only)
perf stat -e context-switches,cpu-migrations ./ipcbench -t shm -w futex -s 64 -p samecpu -o /tmp/p
objdump -d --no-show-raw-insn ipcbench | less                   # the timed loop, see Makefile
```

### Cross-check against established tools

`crosscheck.sh` runs lmbench (`lat_unix`, `lat_tcp`, `lat_pipe`) and `perf bench sched
pipe` beside ipcbench on the same isolated CPU. It also counts system calls per
round trip from outside the process, with kernel tracepoints (`perf stat`) and
`strace -c`.

```sh
sudo LMBENCH_BIN=/path/to/lmbench/bin/x86_64-linux-gnu ./crosscheck.sh   # after the isolation reboot
python3 crosscheck_summary.py results/<run>_crosscheck
```

The 2026-12-06 run on m5zn.metal is in
[`results/20261206-182650_crosscheck/`](results/20261206-182650_crosscheck/README.md).

- **Latency.** ipcbench's mean same-CPU round trip was 5–7% below lmbench's for
  Unix sockets and TCP.
- **System calls.** The tracepoint counts matched ipcbench's own counts in all 11
  configurations.
- **Reproducibility.** The October same-CPU medians reproduced within 2%.
