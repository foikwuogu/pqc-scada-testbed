# Codebook

## data/raw/phaseA_handshakes.jsonl (one JSON object per handshake; written by `pqbench mem`)

| Field | Meaning |
|---|---|
| sig | Certificate algorithm at every PKI level: rsa2048, ecdsa-p256, mldsa44, mldsa65 |
| group | Requested TLS key-exchange group (the only one offered) |
| mode | full or resumed (resumed uses the ticket from the preceding full handshake) |
| tickets | stateless (OpenSSL default) or stateful (server session cache, SSL_OP_NO_TICKET) |
| mtls | 1 = mutual TLS (both sides send leaf + intermediate), 0 = server-only |
| iter | Iteration number (0-199); warm-up runs are not written |
| reused | 1 if the session was resumed |
| neg_group / peer_sig | Group and signature type actually negotiated (QA checks these) |
| cpu_client_us / cpu_server_us | Process CPU time spent inside each side's SSL_do_handshake calls (microseconds) |
| hs_wall_us | Wall time of the in-memory handshake (both sides, one process) |
| peak_heap_client / peak_heap_server | Peak live OpenSSL heap bytes attributed to each side during the handshake |
| flights | List of [direction, bytes, sender_cpu_us, post_handshake]; direction 0 = master -> outstation, 1 = outstation -> master; bytes are TLS bytes on the wire (records, no TCP/IP) |
| app.* | [plaintext bytes, TLS record bytes] for the Modbus and DNP3 request and response |

## data/raw/cert_sizes.jsonl
DER size in bytes of root, intermediate, server leaf and client leaf certificates per algorithm.

## data/processed/handshake_summary.csv (one row per configuration; medians over 200 runs)
f1..f4_bytes are the four flights (ClientHello; server flight to Finished; client certificate,
CertificateVerify and Finished; post-handshake NewSessionTicket). bytes_master_to_rtu and
bytes_rtu_to_master sum the flights by direction. cpu_*_med_us / p95_us, heap_*_med, reused_share,
and the plaintext / TLS sizes of each application frame follow the raw fields above.

## data/processed/scenarios.txt
Input to bin/linksim: `<id> <dir>:<bytes>:<cpu_us> ...`. The id is
`sig|group|mode|tickets|mtls<0|1>|<dnp3|modbus>`. The poll request is added to the client's last
flight and the poll response to the server's last flight. Two `plaintext|...` rows are unsecured
reference polls.

## data/processed/linkmodel.csv (one row per scenario x profile x loss rate)
| Field | Meaning |
|---|---|
| runs | Monte Carlo trials (1 when loss = 0) |
| median_ms, p95_ms | Time from first SYN to the complete poll response (-1 if the median/p95 run did not finish within 120 s) |
| mean_ms | Mean over runs finishing within 30 s |
| fail10, fail30 | Share of runs not finished within 10 s / 30 s |
| mean_wire_bytes | Mean bytes on the link including TCP/IP and link framing, retransmissions and ACKs |
| mean_retx | Mean retransmitted data segments per run |
| first_ms | Time of the loss-free run |

## data/raw/phaseB_*.jsonl (written by `pqbench client` under phaseB/run_netem.sh)
label (`profile|loss<pct>|<tickets>`), sig, group, app, mtls, mode, iter, ok, why (failure stage),
reused, t_connect_ms, t_handshake_ms, t_first_poll_ms (from connect() start), cpu_client_us,
tls_tx / tls_rx (TLS bytes through the socket).

## paper/stats.json
Every number quoted in the README, the manuscripts and any summary. Rebuilt by code/05_figures.py.
