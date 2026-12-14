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

Every packet adds 52 bytes of TCP/IPv4 header (20 + 20 + 12 for timestamps); radio profiles add
8 bytes of link framing (assumption).

Sources (accessed 2026-12-13): see the reference list in `paper/references.md`.
