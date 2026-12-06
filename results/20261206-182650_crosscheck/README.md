# Cross-check against established tools (2026-12-06)

The harness was written with an AI coding assistant, so its numbers needed checking
against tools that share none of its code. This run did that on the same kind of
machine as the main dataset: AWS m5zn.metal, the same Amazon Linux image and kernel
(6.18.54), the same CPU isolation, turbo off, idle states held off. Every
measurement ran at 3,776 MHz, and no run raised a warning.

`crosscheck.sh` (repository root) produced this folder, and
`crosscheck_summary.py` produced [`crosscheck_summary.md`](crosscheck_summary.md),
which has every number.

## What it shows

**1. The latencies agree with lmbench.**

- **Pinning.** Both processes ran on the same isolated CPU, so the placement was
  identical for every tool.
- **Comparing like with like.** lmbench reports the median of several batch
  averages, so the fair comparison uses ipcbench's mean, not its median.

| Same-CPU round trip, 64 B | ipcbench mean | lmbench | Difference |
| --- | --- | --- | --- |
| Unix socket | 4.85 µs | 5.03–5.25 µs (`lat_unix`) | ipcbench 7% lower |
| TCP loopback | 7.26 µs | 7.65–7.72 µs (`lat_tcp`) | ipcbench 5% lower |

- **Agreement.** Both tools rank the mechanisms the same way and put them within 5–7%
  of each other.
- **Why the gap is in this direction.** ipcbench is the lower one, and it adds no
  hidden cost. It is also the expected direction: lmbench uses `read`/`write`
  where ipcbench uses `send`/`recv`, and ipcbench locks its memory. Neither
  explanation was tested separately.
- **Pipes.** lmbench's `lat_pipe` (2.94 µs) and `perf bench sched pipe` (2.94 µs)
  agree with each other to within 1%. Pipes fall between ipcbench's futex hand-off
  (2.52 µs) and its Unix socket (4.59 µs), as expected for a kernel path that does
  less than a socket.

**2. The system-call counts are confirmed from outside the process.**

- **Method.** `perf stat` counted the kernel's own `raw_syscalls:sys_enter` and
  `syscalls:sys_enter_futex` tracepoints for the whole process tree, divided by the
  110,000 round trips.
- **Result.** In all 11 configurations, the count matches the figure ipcbench
  reports for itself:
  - **Sockets and cross-core or SMT futex:** 4.03 system calls per round trip,
    against ipcbench's 4.00. The extra 0.03 is about 3,000 start-up calls spread over
    110,000 round trips.
  - **Same-CPU futex:** 2.24, against 2.21. This confirms the one-system-call-per-side
    hand-off described in the README.
  - **Busy-polling:** 0.028, all of it start-up, and no futex calls.
- **`strace -c` as a second check.** It shows which calls each path makes:
  - `sendto`/`recvfrom` for sockets;
  - `futex` for the futex ring;
  - none in the loop for busy-polling.

  strace stops the process at every system call, which changes the futex hand-off
  timing. So its futex counts are not comparable, as the README already warns.

**3. The October results reproduce.** On a fresh instance six weeks later, the
same-CPU medians were within 2% of the main dataset:

| Same-CPU, 64 B, one-way | Main dataset (2026-10-23) | This run |
| --- | --- | --- |
| Unix socket | 2,312 ns | 2,291 ns |
| TCP loopback | 3,662 ns | 3,618 ns |
| Futex | 1,278 ns | 1,258 ns |

## Limits of this check

- **Same-CPU only.** lmbench cannot pin its two processes to chosen cores, so this
  check covers the same-CPU placement only.
- **Futex and busy-polling have no third-party counterpart.** Their check is the
  external system-call count and the byte-for-byte `--verify` run.
- **The raw samples are not in git.** They are under `*/raw/`, which is ignored.
