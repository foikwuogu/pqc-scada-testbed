# Limitations (read before the discussion section of any paper)

1. **Link timings in Phase A are modelled, not measured.** Handshake bytes, CPU and memory are
   measured from real OpenSSL 3.6.1 handshakes. The time-to-first-poll and failure figures come
   from `code/linksim.c`, a simplified TCP: initial window 10, slow start, RTO per RFC 6298 with
   a Linux-style 200 ms floor, timestamps, Eifel spurious-timeout undo, go-back-N after a real
   timeout. It has no SACK, fast retransmit, delayed ACK, pacing, PEP, or ARQ in the radio.
   Phase B (December 2026, 924 connections in 105 cells over Linux 6.8 TCP and netem) agrees with
   the model within a median 3% (bootstrap 95% CI 2-4%) without loss and at 1% loss. At 5% loss
   the model is pessimistic for large flights (real TCP up to 68% faster; 3/10 measured failures
   at 9.6 kbps against 86% modelled), because it lacks SACK and fast retransmit; netem in turn is
   optimistic, because it drops packets before they use link time. The two bracket reality.
   No real radio, cellular or satellite link has been used. Model equations: manuscript III-B.
2. **Half duplex is modelled only in Phase A.** netem shapes each direction independently, so
   Phase B radio runs are a full-duplex lower bound.
3. **Loss is independent per packet.** Real radio and satellite loss is bursty; bursts hurt
   large flights more, so the post-quantum penalty under real fading is likely larger than shown.
4. **CPU and memory come from x86-64 processors.** Field outstations are slower. Slower CPUs are
   modelled, not measured: `code/08_cpu_sensitivity.sh` scales every CPU time by 10 and 50; at
   x50 the 9.6 kbps ML-DSA-44 time is unchanged (32.0 s) and LTE-M grows from 1.02 to 1.12 s.
   The Raspberry Pi run (`phaseB/shape_host.sh`) is still to do; microcontroller RTUs are not covered.
5. **Heap figures are peak OpenSSL allocations per side** from a counting allocator; they exclude
   the stack, the application and the TCP buffers.
6. **One PKI shape.** Root -> intermediate -> leaf, intermediate sent, same algorithm at every level.
   Mixed chains (for example an ML-DSA root over ECDSA leaves), certificate compression
   (RFC 8879), cached intermediates and KEMTLS are not measured; each would shrink the
   post-quantum flights.
7. **Application traffic is one poll.** A DNP3 integrity poll (27 B request, 225 B response) and a
   Modbus FC03 read of 10 registers, built by the harness (not OpenDNP3 / pymodbus) and checked
   field by field against IEEE 1815 and Modbus/TCP by `code/09_frame_check.py`. Long-lived sessions amortise the handshake; the results apply
   to connection set-up, reconnection after an outage, and polling designs that reconnect.
8. **Link parameters are assumptions** anchored to FCC rules (47 CFR 90.203(j), 90.209), 3GPP
   UE category M1, satellite measurement studies, and manufacturer / operator data, labelled as
   such (docs/LINK_PROFILES.md, manuscript III-C); not field measurements from a pipeline network.
11. **Small measured samples.** Phase B cells hold 3-10 connections; measured failure shares carry
    wide Wilson intervals (for 0/10, 0-28%). Model cells use N = 2000 (Wilson half-width <= 2.2 pp).
9. **Timeout of 30 s** (and 10 s sensitivity) is a stand-in for master-station connection
   timeouts, which vary by product and configuration.
10. **Single implementation.** OpenSSL 3.6.1 defaults (for example one session ticket, the
    ec_point_formats behaviour) shape the byte counts; other TLS stacks will differ slightly.
12. **Phase C ran on one Windows PC, full duplex, 10-30 connections per cell.** 9,660 connections
    in 378 cells. Until PR #11 the cell script discarded any cell with a failed connection, so the
    first run lost two 10 % loss cells (each had at least one failed connection, count unknown);
    they were rerun with the fix (`data/raw/phaseC_redo_desktop-97dt35g.jsonl`, all 40 completed). netem cannot emulate half duplex, so radio times are a lower bound.
    CPU and peak RSS are from the x86-64 PC under WSL2, not a field device. The OpenDNP3 master
    checks the outstation's certificate chain but not its name.
13. **Three newer profiles are not in Phase B.** private-lte, lte450 and microwave-licensed are in
    the model and measured with the real stacks in Phase C, not in the Phase B measurements.
