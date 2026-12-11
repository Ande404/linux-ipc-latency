#!/bin/bash
# crosscheck.sh: check ipcbench against tools it does not share code with.
#
#   1. lmbench lat_unix / lat_tcp / lat_pipe and `perf bench sched pipe`, pinned to
#      one CPU, next to ipcbench's own same-CPU runs on the same boot.
#   2. System calls per round trip counted from outside the process, with kernel
#      tracepoints (`perf stat`) and with `strace -c`, next to the count ipcbench
#      reports for itself.
#
# Run as root on the bare-metal machine after the isolation reboot (README, "Boot
# configuration"), from the repository directory:
#     sudo LMBENCH_BIN=/path/to/lmbench/bin/<arch> ./crosscheck.sh
# Output: results/<timestamp>_crosscheck/
set -u
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
LM=${LMBENCH_BIN:?set LMBENCH_BIN to the lmbench bin/ARCH directory}
REPS=${REPS:-5}
OUT=results/$(date -u +%Y%m%d-%H%M%S)_crosscheck
mkdir -p "$OUT"
CPU=$(./ipcbench --topo | awk '$1 == "placement" && $2 == "samecpu" {print $3; exit}')
CPU=${CPU:-1}

# Same machine state as run_all.sh: idle states held off, no turbo, fixed governor.
exec 9> /dev/cpu_dma_latency; printf '0' >&9
echo 1 > /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null || true
for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance > "$g" 2>/dev/null; done
# Let the clock settle: a first run straight after writing no_turbo still ran at turbo speed.
sleep 15

{
    echo "== crosscheck environment, $(date -u +%FT%TZ)"
    uname -a; echo; cat /proc/cmdline; echo
    echo "isolated: $(cat /sys/devices/system/cpu/isolated)"
    echo "no_turbo: $(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null)"
    echo "governor cpu$CPU: $(cat /sys/devices/system/cpu/cpu$CPU/cpufreq/scaling_governor 2>/dev/null)"
    grep -m1 'model name' /proc/cpuinfo
    ./ipcbench --virt
    echo "pinned CPU for same-CPU runs: $CPU"
    perf --version; strace -V | head -1
    echo "lmbench: $(git -C "$LM/../.." rev-parse HEAD 2>/dev/null || echo unknown)"
} > "$OUT/env.txt" 2>&1

# ---- 1. latency next to established tools (same CPU, so placement is identical) ----
for r in $(seq 1 "$REPS"); do
    for spec in "uds" "tcp" "shm -w futex"; do
        ./ipcbench -t $spec -s 64 -p samecpu -r "$r" -o "$OUT/ipcbench" > /dev/null 2>> "$OUT/progress.log"
    done
    taskset -c "$CPU" "$LM/lat_unix" -m 64 2>> "$OUT/lmbench.txt"
    taskset -c "$CPU" "$LM/lat_pipe" 2>> "$OUT/lmbench.txt"
    taskset -c "$CPU" "$LM/lat_tcp" -s; sleep 1
    taskset -c "$CPU" "$LM/lat_tcp" -m 64 127.0.0.1 2>> "$OUT/lmbench.txt"
    "$LM/lat_tcp" -S 127.0.0.1
    taskset -c "$CPU" perf bench sched pipe -l 200000 >> "$OUT/perf_bench_pipe.txt" 2>&1
done

# ---- 2. system calls per round trip, counted from outside -------------------------
CONFIGS="tcp:samecpu tcp:smt tcp:cross uds:samecpu uds:smt uds:cross
shm-futex:samecpu shm-futex:smt shm-futex:cross shm-busypoll:smt shm-busypoll:cross"
for c in $CONFIGS; do
    t=${c%%:*}; p=${c##*:}
    case $t in shm-*) args="-t shm -w ${t#shm-}";; *) args="-t $t";; esac
    perf stat -x, -e raw_syscalls:sys_enter,syscalls:sys_enter_futex \
        -o "$OUT/perfstat_${t}_${p}.csv" -- \
        ./ipcbench $args -s 64 -p "$p" -n 100000 -o "$OUT/perfstat_runs" > /dev/null 2>> "$OUT/progress.log"
done
for c in "shm-futex:samecpu" "shm-futex:cross" "uds:samecpu" "shm-busypoll:cross"; do
    t=${c%%:*}; p=${c##*:}
    case $t in shm-*) args="-t shm -w ${t#shm-}";; *) args="-t $t";; esac
    strace -f -c -o "$OUT/strace_${t}_${p}.txt" \
        ./ipcbench $args -s 64 -p "$p" -n 20000 -o "$OUT/strace_runs" > /dev/null 2>> "$OUT/progress.log"
done
echo "done: $OUT"
