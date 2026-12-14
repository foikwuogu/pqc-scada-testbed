# Literature review: post-quantum TLS for SCADA over constrained links

Searched 2026-12-13/14 (IACR ePrint, IEEE Xplore, ACM DL, dblp, publisher pages, government
sources). Numbers in brackets are the manuscript reference numbers (`paper/references.md`).
Source type is given for every item, because the peer review asked us to separate standards,
peer-reviewed research, reports and manufacturer data.

## 1. Standards and policy (what operators must eventually do)

| Ref | Source | Type | What it establishes for this paper |
|---|---|---|---|
| [1], [2] | FIPS 203 (ML-KEM), FIPS 204 (ML-DSA), 2024 | Standard | Key and signature sizes; every byte-growth check in QA |
| [3] | NIST IR 8547 | Technical report | Deprecation, then disallowance, of RSA/ECC |
| [4] | Executive Order 14412, June 22, 2026 | Executive order | Deadlines (key establishment 2030, signatures 2031) apply to federal high-value assets and high-impact systems, including covered contractors' systems. For critical infrastructure the order directs CISA to assist owners and operators; it does not impose the dates on private pipeline operators. The introduction now says this explicitly. |
| [5] | IEC 62351-3:2023 | Standard | TLS profile with mutual authentication for TCP-based SCADA protocols |
| [24]-[27] | RFC 8446, 6298, 3522, 8879 | Standards | TLS 1.3; RTO; Eifel; certificate compression |
| [29] | 47 CFR 90.203(j), 90.209 | Regulation | 12.5 kHz channels since 2013; data equipment >= 4,800 bit/s per 6.25 kHz, i.e. 9.6 kbps per 12.5 kHz channel: the basis for the 9.6 kbps profile |
| [30] | 3GPP TS 36.306 | Standard | UE category M1 (LTE-M) |

## 2. Post-quantum TLS performance on networks (fixed processor, varied network)

| Ref | Study | Type | Relevance and gap |
|---|---|---|---|
| [6] | Paquin, Stebila, Tamvada, PQCrypto 2020 | Peer-reviewed | netem framework; latency hides compute differences. Server-only authentication, web-scale links. |
| [7] | Sikeridis, Kampanakis, Devetsikiotis, NDSS 2020 | Peer-reviewed | PQ certificates in TLS 1.3; viable signature families. Server-only. |
| [8] | Kampanakis, Childs-Klein, MADWeb 2024 | Peer-reviewed | Data-heavy PQ handshakes vs time-to-last-byte, unstable networks. Web traffic. |
| [38] | Sosnowski et al., CoNEXT 2023 companion | Peer-reviewed | Large-scale PQ TLS 1.3 measurement on server hardware. |

## 3. Post-quantum TLS on constrained processors (fixed network, varied processor)

| Ref | Study | Type | Relevance and gap |
|---|---|---|---|
| [32] | Bürstinghaus-Steinbach et al., ASIA CCS 2020 | Peer-reviewed | Kyber + SPHINCS+ in mbed TLS on ARM / Xtensa boards |
| [33] | Tasopoulos et al., ISPEC 2022 | Peer-reviewed | PQ TLS 1.3 time, memory, traffic on a Cortex-M4 (256 KB SRAM) |
| [34] | Gonzalez, Wiggers, SPACE 2022 | Peer-reviewed | KEMTLS vs PQ TLS on a Cortex-M4; KEMTLS up to 38% faster handshakes |
| [35] | Schöffel et al., Sensors 2022 | Peer-reviewed (open access) | Latency and energy of PQ TLS in a low-power IoT infrastructure |

None of these varies the link down to 9.6 kbps or studies mutual-authentication ticket design.

## 4. Handshake-size reduction

[9] intermediate suppression (CSCML 2022), [10] approximate-membership suppression (ePrint
preprint), [15] the expired `draft-kampanakis-tls-scas` (historical background only), [11] mixed
certificate chains (ASIA CCS 2022), [12] KEMTLS (CCS 2020), [27] certificate compression.

## 5. Industrial control systems

| Ref | Study | Type | Relevance and gap |
|---|---|---|---|
| [13] | S. Paul, dissertation, TU Darmstadt 2022, doi 10.26083/tuprints-00021368 | Dissertation | Transition of IIoT protocols to PQC |
| [36] | Paul, Scheible, Wiemer, J. Computer Security 30(4), 2022 | Peer-reviewed | PQ and hybrid OPC UA with X.509, three security levels |
| [37] | Ponnuru et al., IEEE Trans. Consumer Electronics 71(3), 2025 | Peer-reviewed | Hybrid ML-KEM/ECDH authentication for DNP3-SAB (changes the protocol rather than using TLS) |
| [14] | Lamb, White, SAND2026-20356C, Apr. 2026 | Technical presentation | TLS with X25519MLKEM768 on Raspberry Pi 5, short-range links, nuclear I&C |

Also found and read, not cited (outside scope or not peer-reviewed yet): smart-grid KEM
benchmarks on a campus DER testbed (Rydecki and Panwar, NMSU preprint); an IEC 61850
crypto-agile bump-in-the-wire framework (Gstür et al., 2026); an ESP32-S3 ML-KEM/ML-DSA
benchmark for IEC 61850 GOOSE timing (IACR ePrint 2026/2384); AmphiKey hybrid AKEM for smart
grid (arXiv 2509.01701); a 2026 survey of ICS encryption (MDPI J. Cybersecurity and Privacy 6(1)).

## 6. Link parameters

| Profile | Basis | Sources |
|---|---|---|
| Radio 9.6 / 19.2 kbps, 12.5 kHz | Regulation; manufacturer data for radios meeting it | [29]; [16]-[18] (manufacturer data, labelled) |
| LTE-M 300/375 kbps, HD-FDD | Standard (category); industry association and manufacturer data (rates) | [30]; [19]; [20] |
| GEO 300 ms one way, no PEP | Peer-reviewed / preprint measurement: RTT >= 600 ms typical | [21] (replaces the 2009 trade-press article) |
| LEO 20 ms | Peer-reviewed measurement; operator report | [31]; [22] |

## 7. The gap this paper fills

No study found measures post-quantum TLS 1.3 with mutual authentication, as IEC 62351-3 requires,
for SCADA polling over narrowband radio, cellular IoT and satellite links, or examines how
session-ticket design interacts with post-quantum client certificates. The closest are [6]
(netem, web), [14] (Pi, short range), [33]-[35] (embedded CPU), [36]-[37] (industrial protocols,
not link-constrained). This claim should be re-checked by the authors before submission.
