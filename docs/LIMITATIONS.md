# Limitations (read before the discussion section of any paper)

1. **Link timings in Phase A are modelled, not measured.** Handshake bytes, CPU and memory are
   measured from real OpenSSL 3.6.1 handshakes. The time-to-first-poll and failure figures come
   from `code/linksim.c`, a simplified TCP: initial window 10, slow start, RTO per RFC 6298 with
   a Linux-style 200 ms floor, timestamps, Eifel spurious-timeout undo, go-back-N after a real
   timeout. It has no SACK, fast retransmit, delayed ACK, pacing, PEP, or ARQ in the radio.
   Phase B (December 2026, 789 connections over Linux 6.8 TCP and netem) agrees with the model
   within a median 3% without loss and at 1% loss. At 5% loss the model is pessimistic for large
   flights (real TCP up to 68% faster), because it lacks SACK and fast retransmit; netem in turn
   is optimistic, because it drops packets before they use link time. The two bracket reality.
2. **Half duplex is modelled only in Phase A.** netem shapes each direction independently, so
   Phase B radio runs are a full-duplex lower bound.
3. **Loss is independent per packet.** Real radio and satellite loss is bursty; bursts hurt
   large flights more, so the post-quantum penalty under real fading is likely larger than shown.
4. **CPU and memory come from an x86-64 cloud vCPU.** Field outstations are slower. Phase A shows
   computation is under a few milliseconds per handshake there; Phase B on a Raspberry Pi gives
   an ARM measurement; microcontroller-class RTUs are not covered.
5. **Heap figures are peak OpenSSL allocations per side** from a counting allocator; they exclude
   the stack, the application and the TCP buffers.
6. **One PKI shape.** Root -> intermediate -> leaf, intermediate sent, same algorithm at every level.
   Mixed chains (for example an ML-DSA root over ECDSA leaves), certificate compression
   (RFC 8879), cached intermediates and KEMTLS are not measured; each would shrink the
   post-quantum flights.
7. **Application traffic is one poll.** A DNP3 integrity poll (27 B request, 225 B response) and a
   Modbus FC03 read of 10 registers. Long-lived sessions amortise the handshake; the results apply
   to connection set-up, reconnection after an outage, and polling designs that reconnect.
8. **Link parameters are assumptions** anchored to vendor and operator publications
   (docs/LINK_PROFILES.md), not field measurements from a pipeline network.
9. **Timeout of 30 s** (and 10 s sensitivity) is a stand-in for master-station connection
   timeouts, which vary by product and configuration.
10. **Single implementation.** OpenSSL 3.6.1 defaults (for example one session ticket, the
    ec_point_formats behaviour) shape the byte counts; other TLS stacks will differ slightly.
