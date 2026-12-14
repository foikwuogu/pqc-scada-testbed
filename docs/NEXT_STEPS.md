# Next steps (v0.2 and later)

1. **Phase B results** on a Linux laptop and a Raspberry Pi; model-vs-measured table in the paper.
2. **Mitigation experiments**, each a one-flag change to pqbench:
   - intermediate certificate omitted (client pre-loaded), quantifying the suppression of [9], [10]
   - mixed chains: ML-DSA root over ECDSA intermediate and leaves [11]
   - TLS certificate compression (RFC 8879) where OpenSSL supports it
3. **Burst loss** in the model (Gilbert-Elliott) and in netem (`loss gemodel`).
4. **Real radio channel**: srsRAN private LTE between two hosts (links to UTA networking work), and
   a pair of licensed narrowband radios if a vendor or operator can lend them.
5. **Other stacks**: wolfSSL and mbedTLS builds of the same matrix, for embedded outstations.
6. **IEC 60870-5-104** frames alongside DNP3 and Modbus.
7. **Annual re-run** as OpenSSL, IEC 62351 and NIST guidance change; append results under a new version.
