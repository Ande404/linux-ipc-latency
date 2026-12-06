# Cross-check summary

## 1. Same-CPU round trip: ipcbench next to lmbench and perf bench

Both processes pinned to the same isolated CPU. ipcbench: median of 5 runs of its p50 one-way latency, doubled to a round trip. lmbench: median of 5 runs of its reported round-trip latency. perf bench sched pipe: median of 5 runs of usecs/op (one op = one round trip).

| Mechanism | ipcbench median round trip (µs) | ipcbench mean round trip (µs) | Established tool | Tool round trip (µs) | Difference, mean vs tool |
| --- | --- | --- | --- | --- | --- |
| Unix socket, 64 B | 4.59 | 4.85 | lmbench lat_unix -m 64 | 5.22 | -7.2% |
| TCP loopback, 64 B | 7.22 | 7.26 | lmbench lat_tcp -m 64 | 7.67 | -5.3% |
| Shared memory + futex, 64 B | 2.52 | 2.61 | (no equivalent tool) | | |
| Pipe, 1 B (not in ipcbench) | | | lmbench lat_pipe | 2.94 | |
| Pipe (not in ipcbench) | | | perf bench sched pipe | 2.94 | |

Raw values: lmbench unix: 5.228, 5.051, 5.249, 5.028, 5.222; lmbench pipe: 2.945, 2.919, 2.946, 2.948, 2.936; lmbench tcp: 7.675, 7.667, 7.655, 7.654, 7.715; perf bench: 2.960, 2.927, 2.918, 2.941, 2.936; ipcbench p50 one-way ns: uds/na: 2294, 2293, 2276, 2290, 2293; tcp/na: 3610, 3634, 3610, 3607, 3630; shm/futex: 1256, 1272, 1260, 1258, 1256

## 2. System calls per round trip, counted from outside

`perf stat` counts kernel tracepoints for the whole ipcbench process tree (client + server), including start-up, warm-up and calibration; the count is divided by 110,000 round trips (10,000 warm-up + 100,000 timed). ipcbench's own figure is client + server per round trip.

| Configuration | ipcbench's own count (client + server) | perf: all syscalls / round trip | perf: futex syscalls / round trip |
| --- | --- | --- | --- |
| shm-busypoll cross | 0.000 + 0.000 = 0.000 | 0.028 | 0.000 |
| shm-busypoll smt | 0.000 + 0.000 = 0.000 | 0.028 | 0.000 |
| shm-futex cross | 2.000 + 2.000 = 4.000 | 4.028 | 3.999 |
| shm-futex samecpu | 1.104 + 1.104 = 2.208 | 2.237 | 2.209 |
| shm-futex smt | 2.000 + 2.000 = 4.000 | 4.028 | 4.000 |
| tcp cross | 2.000 + 2.000 = 4.000 | 4.029 | 0.000 |
| tcp samecpu | 2.000 + 2.000 = 4.000 | 4.029 | 0.000 |
| tcp smt | 2.000 + 2.000 = 4.000 | 4.029 | 0.000 |
| uds cross | 2.000 + 2.000 = 4.000 | 4.029 | 0.000 |
| uds samecpu | 2.000 + 2.000 = 4.000 | 4.029 | 0.000 |
| uds smt | 2.000 + 2.000 = 4.000 | 4.029 | 0.000 |

## 3. strace -c (second, independent counter; 20,000 timed + 10,000 warm-up round trips)

strace stops the process at every system call, so it changes timing and can change scheduling; it is a check on which calls are made, not on the same-CPU hand-off count.

### shm-busypoll_cross

```
% time     seconds  usecs/call     calls    errors syscall
------ ----------- ----------- --------- --------- ------------------
 38.28    0.001945           3       623        84 openat
 20.43    0.001038           1       521           read
 18.93    0.000962           1       541           close
 16.36    0.000831           1       541           fstat
  2.22    0.000113           0       151           mmap
  1.59    0.000081          40         2           mlockall
  0.49    0.000025           1        18           clock_nanosleep
  0.45    0.000023          11         2           sched_setaffinity
  0.43    0.000022           1        22         1 wait4
  0.41    0.000021          10         2           clone
```

### shm-futex_cross

```
% time     seconds  usecs/call     calls    errors syscall
------ ----------- ----------- --------- --------- ------------------
 50.75    0.261664           4     60075     30006 futex
 47.63    0.245563       11161        22         1 wait4
  0.52    0.002703           4       623        84 openat
  0.38    0.001983           3       521           read
  0.24    0.001261           2       541           close
  0.22    0.001109           2       541           fstat
  0.12    0.000611           4       151           mmap
  0.06    0.000323           4        70           write
  0.02    0.000124           3        32           mprotect
  0.01    0.000044           1        35           pread64
```

### shm-futex_samecpu

```
% time     seconds  usecs/call     calls    errors syscall
------ ----------- ----------- --------- --------- ------------------
 61.78    0.322292           5     60005     29991 futex
 37.76    0.196975       17906        11         1 wait4
  0.15    0.000794           1       623        84 openat
  0.07    0.000357           5        70           write
  0.07    0.000348           0       521           read
  0.06    0.000331           0       541           close
  0.06    0.000303           0       541           fstat
  0.03    0.000136           0       151           mmap
  0.01    0.000064          16         4         2 mkdir
  0.01    0.000042           7         6           munmap
```

### uds_samecpu

```
% time     seconds  usecs/call     calls    errors syscall
------ ----------- ----------- --------- --------- ------------------
 37.96    0.447743       26337        17         1 wait4
 33.84    0.399196           6     60001           recvfrom
 28.07    0.331132           5     60001           sendto
  0.06    0.000653           1       521           read
  0.03    0.000324           2       150           mmap
  0.01    0.000125           3        32           mprotect
  0.01    0.000105           0       623        84 openat
  0.00    0.000044           0       543           close
  0.00    0.000044           0       541           fstat
  0.00    0.000028           0        35           pread64
```

