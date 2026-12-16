# PQC SCADA testbed: data

Measurements of post-quantum TLS 1.3 (ML-KEM key exchange, ML-DSA certificates) for a bare TLS
handshake, DNP3/TLS and Modbus/TLS over seven emulated SCADA link profiles. Produced by the
`pqc-scada-testbed` repository (`scripts/run_all.sh`); `SOURCE_COMMIT` names the exact commit and
`source-snapshot.tar.gz` contains it. Licence: CC BY 4.0 (`LICENSE-DATA`); code: MIT.

**Hardware caveat.** All links were emulated in software on one x86-64 Linux cloud VM (details in
`handshake/run_meta.jsonl`). CPU and memory columns describe that VM, not a Raspberry Pi or an RTU.
Link-profile fields listed in each profile's `guess` array in `profiles.json` are assumptions.

## Files

| Path | Content |
|---|---|
| `profiles.json` | link profiles used (rates, one-way delay, jitter, loss, half duplex, per-packet airtime, queue), with `guess` and `sources` per profile |
| `handshake/raw.csv` | one row per TLS handshake |
| `handshake/summary.csv` | one row per (run, variant, profile, loss, key exchange, certificate) |
| `handshake/summary.md` | headline tables |
| `handshake/slowdown_ci.csv` | slowdown ratios vs X25519 + ECDSA P-256 with 95 % bootstrap CI |
| `handshake/run_meta.jsonl`, `scada/run_meta.jsonl` | host, kernel, CPU model, OpenSSL version, arguments of each run |
| `handshake/log_*.txt`, `scada/log_*.txt` | emulator and server logs |
| `scada/raw.jsonl` | one JSON object per DNP3 or Modbus connection |
| `scada/summary.csv`, `scada/summary.md` | per-cell summaries |
| `scada/superseded/` | earlier DNP3 rows for the three slow links, measured before the master's task start timeout was fixed; kept for transparency, not used in summaries or figures (see its README) |
| `figures/*.pdf`, `figures/*.png` | figures; `figures/data/*.csv` holds exactly the numbers each figure plots |
| `certs/<alg>/*.crt` | the public certificates used (no private keys); their sizes determine the bytes on the wire |
| `SHA256SUMS` | checksums of every file |

## `handshake/raw.csv` columns

| Column | Meaning |
|---|---|
| `run` | `nominal` (profile's nominal loss), `sweep` (loss sweep) or `mitigation` |
| `variant` | `baseline`, `resume` (PSK resumption from a session ticket), `fullchain` (root CA also sent), `nagle` (no TCP_NODELAY), `initcwnd20` (TCP initial window 20), `ossl34` (OpenSSL 3.4 + oqs-provider) |
| `backend` | crypto library used |
| `profile`, `loss_pct` | link profile and packet loss applied in both directions (%) |
| `kem` | `x25519`, `p256` (ECDHE P-256), `x25519mlkem768` (hybrid), `mlkem768` (pure ML-KEM) |
| `cert` | `ecdsa-p256`, `mldsa44`, `mldsa65` (root and leaves use the same algorithm) |
| `mtls` | 1 = mutual TLS (both sides present a certificate) |
| `i` | repetition index within the test case |
| `ok`, `error` | 1 = handshake and first request/response completed; otherwise `timeout` (60 s), `ssl_error`, `connect`, ... |
| `tcp_ms` | TCP connect time |
| `tls_ms` | TLS handshake after TCP, until the client has sent Finished |
| `handshake_ms` | `tcp_ms + tls_ms` |
| `app_rtt_ms` | first 64-byte request to response; includes the server's verification of the client certificate |
| *time to first response* | `handshake_ms + app_rtt_ms` (headline metric; computed, not stored) |
| `total_ms` | wall time of the whole attempt including shutdown |
| `cli_cpu_us`, `srv_cpu_us` | handshake CPU time on each side (thread CPU clock), microseconds |
| `cli_peak_heap`, `srv_peak_heap` | peak heap allocated by OpenSSL during the handshake, bytes |
| `cli_hs_out`, `cli_hs_in`, `srv_hs_out`, `srv_hs_in` | TLS-layer handshake bytes sent/received by each side |
| `wire_c2s_*`, `wire_s2c_*` | IP packets, bytes (incl. TCP/IP headers and retransmissions) and packets dropped by the loss model, per direction, counted by the link emulator for the whole connection |
| `wire_qdrop` | packets dropped by the emulated queue |
| `group`, `peer_sigalg`, `cipher` | negotiated values as reported by OpenSSL |
| `resumed` | 1 = the handshake resumed a session (variant `resume`) |
| `seed` | loss-model seed of the cell |
| `started_utc` | time the batch started |

## `scada/raw.jsonl` fields

| Field | Meaning |
|---|---|
| `run`, `profile`, `loss_pct` | as above (`run` is `nominal` or `sweep`) |
| `proto` | `dnp3` (OpenDNP3 3.1.2, patched) or `modbus` (pymodbus 3.16.3) |
| `group` | `ecdhe` (X25519), `p256`, `hybrid` (X25519MLKEM768), `mlkem768` |
| `sig` | `ecdsa-p256`, `mldsa44`, `mldsa65` |
| `i`, `n`, `polls` | connection index, connections in the test case, polls per connection |
| `ok`, `error` | connection, all polls and the control succeeded |
| `task_result` | DNP3 only, on a failed integrity poll: OpenDNP3's task result (e.g. `FAILURE_RESPONSE_TIMEOUT`) |
| `variant` | `default`; `dnp3_tuned` only in `superseded/` (outstation confirm timeouts 60 s) |
| `handshake_ms` | TCP connect + full mutual TLS 1.3 handshake |
| `open_ms` | DNP3 only: channel OPENING to OPEN (adds TLS context creation) |
| `integrity_ms` | DNP3 only: integrity poll (class 1/2/3/0) round trip, the first poll |
| `first_poll_ms` | Modbus only: first read of 10 holding registers |
| *first data* | `handshake_ms` + first poll (computed) |
| `poll_ms_median`, `poll_ms_max` | later polls on the open session |
| `crob_ok` | DNP3 only: Direct Operate on binary output 0 succeeded |
| `timeout_s` | per-request timeout |
| `wall_s` | wall time of the whole test case |
| `wire_*` | emulator counters summed over the test case (`wire_flows` = TCP connections) |
| `combo_master_cpu_s`, `combo_rtu_cpu_s` | user + system CPU of the master / RTU process for the whole test case (GNU time; includes start-up) |
| `combo_master_maxrss_kb`, `combo_rtu_maxrss_kb` | peak resident memory of those processes |
| `seed` | loss-model seed |

## Reproduce

```bash
tar xzf source-snapshot.tar.gz && cd pqc-scada-testbed/emulated
docker build -f docker/Dockerfile -t pqc-scada-testbed .
docker run --rm --privileged -v "$PWD/results:/testbed/results" pqc-scada-testbed
```

Figures and summaries can be regenerated from this deposit alone:
`python3 analysis/make_figures.py --results <deposit folder>` (needs matplotlib) and
`python3 handshake/summarize.py <deposit>/handshake`, `python3 scada/summarize_scada.py <deposit>/scada`.
