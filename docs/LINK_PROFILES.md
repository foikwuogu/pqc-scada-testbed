# Link profiles [VERIFY]

`code/link_profiles.csv` is the single source of link parameters for the model (Phase A) and
for netem (Phase B). "Forward" is SCADA master (TLS client) to outstation/RTU (TLS server).
Each value is an engineering assumption anchored to the public source listed. You must confirm
each row reflects the links pipeline operators actually run, or change it and re-run
`make all`.

| Profile | Fwd / Rev rate | One-way delay | MSS | Duplex | Basis |
|---|---|---|---|---|---|
| radio-9k6 | 9.6 / 9.6 kbps | 50 ms | 536 | half | Licensed VHF/UHF data radios advertise 9,600 bps on 12.5 kHz channels (Ritron DTXM press release; Raveon remote-monitoring page; Aprisa SR article). Delay covers radio keying (Ritron quotes TX/RX attack of 15 ms or less), modem and FEC buffering: assumption. Half duplex: assumption typical of polled point-to-multipoint radios. |
| radio-19k2 | 19.2 / 19.2 kbps | 50 ms | 536 | half | 19,200 bps on 25 kHz (Ritron, Raveon) or on 12.5 kHz (FreeWave LSR455 product note). |
| lte-m | 300 / 375 kbps | 50 ms | 1400 | full | GSMA Mobile IoT panel: half-duplex LTE-M reaches about 300 kbps downlink and 380 kbps uplink; Nordic Semiconductor lists 300/375 kbps. Latency varies by source (AWS: 10-20 ms; a GSMA-citing summary: 50-150 ms in normal coverage); 50 ms one way is a middle assumption. |
| lte-cat1 | 10 / 5 Mbps | 25 ms | 1400 | full | GSMA: LTE Cat 1 targets 10 Mbps downlink and 5 Mbps uplink. Delay: assumption. |
| geo-vsat | 1 Mbps / 256 kbps | 300 ms | 1400 | full | GEO single-hop propagation is about 270 ms one way / 540 ms round trip (Via Satellite); Viasat cites about 600 ms. Rates are an assumption for a small remote-site VSAT plan. No TCP performance-enhancing proxy is modelled. |
| leo | 100 / 10 Mbps | 20 ms | 1400 | full | Starlink reports 25.7 ms median peak-hour latency in the US (July 2025); RAD's solution brief cites 10-25 Mbps upload. |
| private-lte | 43 / 9.8 Mbps | 6 ms | 1400 | full | srsRAN eNodeB + srsEPC measured 43.1 Mbps down, 9.8 Mbps up and 11.6 ms end-to-end latency (WONS 2023, "Evaluation of Open-Source Mobile Network Software Stacks", https://dl.ifip.org/db/conf/wons2023/wons2023/1570863894.pdf); 11.6 ms read as round trip: assumption. The RTU is the UE, so the slower uplink is outstation -> master. |
| lte450 | 4 / 1 Mbps | 25 ms | 1400 | full | 3GPP LTE band 31 (450 MHz) carriers are 1.4-5 MHz wide; rates scaled from a 3 MHz carrier at cell edge and the 50 ms round trip are assumptions (u-blox / 450 MHz Alliance band descriptions). Phase 2 of the project replaces this row with measurements of a real band 31 link. |
| microwave-licensed | 100 / 100 Mbps | 1 ms | 1400 | full | Licensed point-to-point microwave backhaul (6-11 GHz) carries 100 Mbps and more with per-hop latency well under 1 ms; all values are assumptions. Near-ideal reference link. |

Every packet adds 52 bytes of TCP/IPv4 header (20 + 20 + 12 for timestamps); radio profiles add
8 bytes of link framing (assumption).

Sources (accessed 2026-12-13): see the reference list in `paper/references.md`.

## Source basis after peer review (2026-12-14)

The reviewer asked that link parameters rest on more than product announcements. Each profile
now has a primary basis, with manufacturer data kept only as labelled examples
(manuscript Section III-C, references [16]-[22], [29]-[31]):

| Profile | Primary basis | Supporting, labelled |
|---|---|---|
| radio-9k6 | 47 CFR 90.209 (12.5 kHz channels since 2013) and 90.203(j) (>= 4,800 bit/s per 6.25 kHz = 9.6 kbps per 12.5 kHz) [29] | Ritron, Raveon [16], [17] (manufacturer data) |
| radio-19k2 | Same channel; 19.2 kbps radios in 12.5 kHz exist | FreeWave [18] (manufacturer data) |
| lte-m | 3GPP TS 36.306 UE category M1 [30] | GSMA [19] (industry association); Nordic [20] (manufacturer data) for HD-FDD 300/375 kbps |
| geo-vsat | Endres et al. 2022: GEO RTT of 600 ms or more typical [21]; no PEP assumed | - |
| leo | Michel et al., IMC 2022: ~20 ms minimum latency [31] | Starlink network update [22] (operator data) |
| lte-cat1 | 3GPP Cat-1 10/5 Mbps (as before) | - |
| private-lte | Measured srsRAN small cell (WONS 2023) | - |
| lte450 | 3GPP band 31 carrier widths; rates assumed | u-blox, 450 MHz Alliance (industry) |
| microwave-licensed | Assumption (reference link) | - |

The last three rows were added on 2026-12-16 to cover the project goal's private LTE link and
the licensed 450 MHz and microwave links the author prioritised. They are in the model
(`data/processed/linkmodel.csv`, `paper/figures/figS1_comparison_matrix.png`) and in the
Phase B / C plans (`phaseB/cells_new_profiles.txt`, `scada/cells.txt`), not yet in the
manuscripts, which still describe the original six profiles.
