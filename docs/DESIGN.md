# Design document: PQC SCADA Link Test Bed

**Authors:** Friday Ogochukwu Ikwuogu (lead; Independent Researcher, Odessa, Texas, USA; ORCID 0009-0009-2222-1318), Ayodeji Olutosin Ejiade (Microsoft), Adedayo Adeyemi (Eastern Michigan University), Silas Abutu (Petroleum Training Institute)
**Version:** 0.1 (DRAFT) · December 2026

## 1. Problem

U.S. federal policy now sets deadlines for post-quantum key establishment (2030) and signatures
(2031), and NIST IR 8547 (final, October 2026) schedules the retirement of RSA and elliptic-curve
algorithms. SCADA links secured under IEC 62351-3 use mutual TLS. Swapping in ML-KEM and ML-DSA
multiplies handshake size, and many pipeline links are slow: 9.6 and 19.2 kbps licensed radio,
LTE-M, GEO satellite. Operators need to know where post-quantum TLS is harmless, where it breaks
connection set-up, and which design choices fix it.

## 2. Research questions

- **RQ1:** How many bytes, how much CPU and how much memory does a post-quantum mutual-TLS 1.3
  handshake cost, by key exchange and certificate algorithm?
- **RQ2:** How long does the first secured DNP3 / Modbus poll take on each pipeline link
  profile, and when does it exceed a connection timeout as packet loss rises?
- **RQ3:** How much do hybrid key exchange, ML-DSA parameter choice, session resumption and
  session-ticket design change RQ1 and RQ2?

## 3. Method

| Layer | Phase A (built, this release) | Phase B (author, own hardware) |
|---|---|---|
| Cryptography | Real: OpenSSL 3.6.1 native ML-KEM / ML-DSA | Real: system OpenSSL >= 3.5 on Linux and Raspberry Pi |
| Transport | In-memory, flight-exact | Kernel TCP over veth or Ethernet |
| Link | Discrete-event TCP model (code/linksim.c) | tc netem rate, delay, loss, MTU |
| Output | bytes, CPU, heap, modelled time and failure | measured time, failure, bytes, Pi CPU |

**Factors:** 7 key-exchange groups x 4 certificate algorithms x mutual or server-only x
stateless or stateful tickets x full or resumed handshake; 6 link profiles x 6 loss rates
(0-10%); DNP3 integrity poll and Modbus FC03.

**PKI:** root -> intermediate -> leaf for both outstation (server) and master (client); the
intermediate is sent; the root is trusted.

**Measures:** bytes per flight and direction; CPU per side; peak OpenSSL heap per side; time from
SYN to first secured poll response; share of connections missing a 30 s (and 10 s) timeout.

## 4. Validation

- Byte growth must match FIPS 203 key and ciphertext sizes and FIPS 204 signature sizes
  (automated in code/04_qa.py; passes).
- Every loss-free model time must sit at or above the serialization-plus-propagation lower bound.
- Phase B: measured / modelled median ratio per cell (phaseB/compare.py); the model is trusted
  only where the ratio is close to 1. Large gaps are reported, not hidden.

## 5. Deliverables and venues

1. GitHub repository (private until submission), Zenodo DOI for code + data.
2. Manuscript for IEEE Transactions on Industrial Informatics; IJCIP version from the same results.
3. Blog issue and LinkedIn newsletter summary after submission (Quantum-Safe Pipeline Notes).

## 6. Timeline (14 weeks, from December 2026)

| Weeks | Work |
|---|---|
| 1-2 | Phase A built (done in this release); author reviews, verifies, reads related work |
| 3-6 | Phase B on a Linux laptop, then laptop + Raspberry Pi; optional srsRAN private LTE |
| 7-10 | Re-run model with Phase B corrections; mitigation experiments (intermediate suppression, mixed chains) |
| 11-14 | Final figures, manuscript in the author's voice, submission, Zenodo release |

## 7. Risks

- Model disagrees with Phase B: report both, revise conclusions; the bytes and CPU results stand.
- netem cannot emulate half duplex: add an srsRAN or real radio run if a radio vendor lends a pair.
- Link profiles unrepresentative: ask operator contacts (ISA99, IEEE PES) for typical settings.
