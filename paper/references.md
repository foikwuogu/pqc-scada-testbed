# References (each checked against the source page on 2026-12-13/14; all DOIs re-checked against Crossref / doi.org on 2026-12-19)
#
# Source types: standards and regulation [1]-[5], [24]-[27], [29], [30]; peer-reviewed research [6]-[12], [23], [31]-[38];
# dissertation [13]; technical reports and presentations [3], [14]; preprints [10], [21]; Internet-Draft (expired) [15];
# manufacturer, industry-association and operator data [16]-[20], [22]; software release [28]; statistics texts [39], [40].

[1] NIST, "Module-Lattice-Based Key-Encapsulation Mechanism Standard," FIPS 203, Aug. 2024.
[2] NIST, "Module-Lattice-Based Digital Signature Standard," FIPS 204, Aug. 2024.
[3] D. Moody, R. Perlner, A. Regenscheid, A. Robinson, D. Cooper, "Transition to Post-Quantum Cryptography Standards," NIST IR 8547, Oct. 2026. https://doi.org/10.6028/NIST.IR.8547
[4] The White House, Executive Order 14412, "Securing the Nation Against Advanced Cryptographic Attacks," June 22, 2026.
[5] IEC 62351-3:2023, "Power systems management and associated information exchange - Data and communications security - Part 3: Communication network and system security - Profiles including TCP/IP," Ed. 2.0, June 2023.
[6] C. Paquin, D. Stebila, G. Tamvada, "Benchmarking post-quantum cryptography in TLS," in Proc. PQCrypto 2020, LNCS 12100, Springer, 2020, pp. 72-91.
[7] D. Sikeridis, P. Kampanakis, M. Devetsikiotis, "Post-quantum authentication in TLS 1.3: A performance study," in Proc. NDSS 2020. https://dx.doi.org/10.14722/ndss.2020.24203
[8] P. Kampanakis, W. Childs-Klein, "The impact of data-heavy, post-quantum TLS 1.3 on the time-to-last-byte of Web connections," in Proc. MADWeb 2024. https://dx.doi.org/10.14722/madweb.2024.23010
[9] P. Kampanakis, M. Kallitsis, "Faster post-quantum TLS handshakes without intermediate CA certificates," in Proc. CSCML 2022, Springer, 2022.
[10] D. Sikeridis, S. Huntley, D. Ott, M. Devetsikiotis, "Intermediate certificate suppression in post-quantum TLS: An approximate membership querying approach," 2022, IACR ePrint 2022/1556.
[11] S. Paul, Y. Kuzovkova, N. Lahr, R. Niederhagen, "Mixed certificate chains for the transition to post-quantum authentication in TLS 1.3," in Proc. ACM ASIA CCS 2022, pp. 727-740. https://doi.org/10.1145/3488932.3497755
[12] P. Schwabe, D. Stebila, T. Wiggers, "Post-quantum TLS without handshake signatures," in Proc. ACM CCS 2020, pp. 1461-1480. https://doi.org/10.1145/3372297.3423350
[13] S. Paul, "On the transition to post-quantum cryptography in the Industrial Internet of Things," Ph.D. dissertation, Technische Universität Darmstadt, Darmstadt, Germany, 2022. https://doi.org/10.26083/tuprints-00021368
[14] C. C. Lamb, G. White, "Encryption effects on short range communication," presented at the Advanced Reactor Safeguards & Security Program Review, Apr. 28-30, 2026, Sandia National Laboratories report SAND2026-20356C (technical presentation).
[15] M. Thomson, P. Kampanakis, C. Bytheway, B. Westerbaan, "Suppressing CA certificates in TLS 1.3," IETF Internet-Draft draft-kampanakis-tls-scas-latest, work in progress (expired; cited as historical background, not as a standard).
[16] Ritron, "DTXM RadioModem," product announcement (manufacturer data: 9,600 bps on 12.5 kHz; 19,200 bps on 25 kHz).
[17] Raveon Technologies, remote monitoring data radios, product information (manufacturer data: 19,200 bps in 25 kHz; 9,600 bps in 12.5 kHz).
[18] FreeWave Technologies, LSR455 licensed-band radio, FierceSensors product note (manufacturer data: 19,200 bps on a 12.5 kHz channel).
[19] GSMA Mobile IoT expert panel, "What is the difference in data throughput between LTE-M/NB-IoT and 3G or 4G?," GSMA (industry association), Oct. 2019.
[20] Nordic Semiconductor, "What is cellular IoT?" (manufacturer data: LTE-M Cat-M1 half-duplex FDD, 300 kbps downlink / 375 kbps uplink).
[21] S. Endres, J. Deutschmann, K.-S. Hielscher, R. German, "Performance of QUIC implementations over geostationary satellite links," arXiv:2202.08228, 2022 (RTTs of 600 ms and more typical for GEO access).
[22] Starlink, "Network update," operator report, July 2025 (operator data: median peak-hour latency in the US 25.7 ms).
[23] M. Mosca, "Cybersecurity in an era with quantum computers: Will we be ready?", IEEE Security & Privacy, vol. 16, no. 5, 2018.
[24] RFC 8446, The Transport Layer Security (TLS) Protocol Version 1.3, 2018.
[25] RFC 6298, Computing TCP's Retransmission Timer, 2011.
[26] RFC 3522, The Eifel Detection Algorithm for TCP, 2003.
[27] RFC 8879, TLS Certificate Compression, 2020.
[28] OpenSSL Project, OpenSSL 3.6.1, Jan. 2026.
[29] U.S. Code of Federal Regulations, Title 47, Part 90, Secs. 90.203(j) (spectrum-efficiency standard: data equipment must support at least 4,800 bit/s per 6.25 kHz of channel bandwidth) and 90.209 (12.5 kHz narrowband channels in 150-174 MHz and 421-512 MHz from Jan. 1, 2013).
[30] 3GPP TS 36.306, "Evolved Universal Terrestrial Radio Access (E-UTRA); User Equipment (UE) radio access capabilities," Release 13 and later (UE category M1).
[31] F. Michel, M. Trevisan, D. Giordano, O. Bonaventure, "A first look at Starlink performance," in Proc. ACM Internet Measurement Conference (IMC) 2022, pp. 130-136. https://doi.org/10.1145/3517745.3561416
[32] K. Bürstinghaus-Steinbach, C. Krauß, R. Niederhagen, M. Schneider, "Post-quantum TLS on embedded systems: Integrating and evaluating Kyber and SPHINCS+ with mbed TLS," in Proc. ACM ASIA CCS 2020, pp. 841-852.
[33] G. Tasopoulos, J. Li, A. P. Fournaris, R. K. Zhao, A. Sakzad, R. Steinfeld, "Performance evaluation of post-quantum TLS 1.3 on resource-constrained embedded systems," in Proc. ISPEC 2022, LNCS 13620, Springer, 2022, pp. 432-451. https://doi.org/10.1007/978-3-031-21280-2_24
[34] R. Gonzalez, T. Wiggers, "KEMTLS vs. post-quantum TLS: Performance on embedded systems," in Proc. SPACE 2022, LNCS 13783, Springer, 2022, pp. 99-117. https://doi.org/10.1007/978-3-031-22829-2_6
[35] M. Schöffel, F. Lauer, C. C. Rheinländer, N. Wehn, "Secure IoT in the era of quantum computers - Where are the bottlenecks?," Sensors, vol. 22, no. 7, art. 2484, 2022. https://doi.org/10.3390/s22072484
[36] S. Paul, P. Scheible, F. Wiemer, "Towards post-quantum security for cyber-physical systems: Integrating PQC into industrial M2M communication," Journal of Computer Security, vol. 30, no. 4, pp. 623-653, 2022. https://doi.org/10.3233/JCS-210037
[37] R. B. Ponnuru, B. Palaniswamy, M. Azab, P. Palmieri, U. Roedig, "Protecting DNP3-SAB (SAv6): A quantum-safe hybrid authentication protocol with moving target defense," IEEE Trans. Consumer Electronics, vol. 71, no. 3, pp. 8383-8395, 2025. https://doi.org/10.1109/TCE.2025.3593848
[38] M. Sosnowski, F. Wiedner, E. Hauser, L. Steger, D. Schoinianakis, S. Gallenmüller, G. Carle, "The performance of post-quantum TLS 1.3," in Companion of the 19th Int. Conf. on emerging Networking EXperiments and Technologies (CoNEXT 2023), ACM, 2023.
[39] E. B. Wilson, "Probable inference, the law of succession, and statistical inference," J. American Statistical Association, vol. 22, no. 158, pp. 209-212, 1927.
[40] B. Efron, R. J. Tibshirani, An Introduction to the Bootstrap. New York: Chapman & Hall, 1993.
[41] M. Chepkoech, N. Mombeshora, B. Malila, J. B. Mwangama, "Evaluation of open-source mobile network software stacks: A guide to low-cost deployment of 5G testbeds," in Proc. 18th Wireless On-Demand Network Systems and Services Conf. (WONS), IEEE, 2023, pp. 56-63. https://dl.ifip.org/db/conf/wons2023/wons2023/1570863894.pdf
[42] 3GPP TS 36.101, "Evolved Universal Terrestrial Radio Access (E-UTRA); User Equipment (UE) radio transmission and reception," 3rd Generation Partnership Project, operating band 31 (Table 5.5-1) and channel bandwidths (Table 5.6.1-1).
