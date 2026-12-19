# Audit against the project goal (2026-12-16)

Goal: measure how much ML-KEM and ML-DSA slow down DNP3 and Modbus/TLS over cellular, private
LTE, radio and satellite links; software on a laptop first, hardware (2 Raspberry Pis, srsRAN)
later. Status of each requirement after this audit:

| Requirement | Status | Where |
|---|---|---|
| ML-KEM and ML-DSA in OpenSSL 3 (goal: liboqs + oqs-provider) | Met, natively. OpenSSL 3.6.1 ships ML-KEM, ML-DSA and X25519MLKEM768; oqs-provider turns its own versions off on OpenSSL >= 3.5. liboqs + oqs-provider remain an optional build (`WITH_OQS=1 scada/build_opendnp3.sh`) for algorithms OpenSSL lacks. | `code/pqbench.c`, `scada/build_opendnp3.sh` |
| OpenDNP3 and pymodbus with TLS | **Was missing** (frames were built by the harness). Added Phase C: patched OpenDNP3 3.1.2 master/outstation and pymodbus 3.16.3 master/RTU over mutual TLS 1.3. | `scada/` |
| tc netem link emulation | Met (Phase B, 924 connections). Phase C uses the same rootless netem namespaces. | `phaseB/`, `scada/run_cell_userns.sh` |
| Links: cellular, private LTE, radio, satellite | Cellular (LTE-M, Cat-1), radio (9.6 / 19.2 kbps), satellite (GEO, LEO) met. **Private LTE was missing**; added with licensed 450 MHz LTE and licensed microwave (author's priority). 9 profiles. | `code/link_profiles.csv`, `docs/LINK_PROFILES.md` |
| Key exchange: ECDHE, X25519MLKEM768, pure ML-KEM | Met: X25519, P-256, X25519MLKEM768, SecP256r1MLKEM768, ML-KEM-512/768/1024. | Phase A, B, C |
| Certificates: ECDSA vs ML-DSA-44/65 | Met (plus RSA-2048). | Phase A, B, C |
| Each combination over 4-5 link profiles | Met in the model for all 9 profiles (`paper/figures/figS1_comparison_matrix.png`); Phase B measured 6 profiles; Phase C measured all 9 with the real stacks (9,620 connections). | `data/processed/linkmodel.csv` |
| Handshake time | Met (model; Phase B measured; Phase C real stacks). | |
| Bytes on the wire | Met (per flight, Phase A; socket bytes, Phase B; netem bytes, Phase C). | |
| CPU and memory on the Pi | Partly: x86-64 only so far; CPU scaled x10 / x50 in the model. Phase C now records CPU and peak RSS of both ends; running it on a Pi gives Pi numbers. | `code/08_cpu_sensitivity.sh`, `scada/run_cell_userns.sh` |
| Failure rate vs packet loss | Met (model to 10%, Phase B 0/1/5%, Phase C measured 0/1/2/5/10%, 0 failures within 60 s). | |
| Raspberry Pis + srsRAN (optional, later) | Not started (hardware phase). Two-host script ready. | `phaseB/shape_host.sh` |

## Security checks

| Check | Result |
|---|---|
| Build with `-Wall -Wextra -Werror` | Passes (one misleading-indentation warning fixed in `linksim.c`). |
| AddressSanitizer + UBSan on harness and model | Clean. |
| gitleaks, full git history | No leaks. |
| shellcheck (warning and up) | Passes after `cd ... || exit` fixes. |
| bandit (medium and up) | Passes (RTU now binds to 127.0.0.1 unless told otherwise). |
| cppcheck | Passes. |
| pip-audit, npm audit | No known vulnerabilities (dependencies are now pinned in `requirements.txt` / `package.json`). |
| GitHub code scanning / Dependabot alerts | Were off and there was no CI. Added `.github/workflows/ci.yml` (all of the above on every push) and `.github/dependabot.yml`. GitHub's own code scanning (CodeQL) needs a public repository or GitHub Advanced Security. |

Fixed defects:

1. `scripts/publish_github.py` printed the GitHub token to the console (the remote URL with the
   token was echoed) and left it in `.git/config` if the push failed. The token now travels only
   as an HTTP header in the git process's environment.
2. `scripts/zenodo_deposit.py` put the Zenodo token in every URL (`?access_token=`), where it
   reaches logs and error messages. It now uses an `Authorization` header.
3. `pqbench certs` wrote private keys world-readable; now 0600.
4. `pqbench server` died from SIGPIPE when a client reset the connection mid-write; it now
   ignores SIGPIPE and has a send timeout.
5. Missing checks on certificate / key loading, socket creation, `--label` (written into JSON)
   and `linksim` arguments (runs = 0 divided by zero).
6. `publish_gate.py` blocked on its own pattern list and missed `.key` files and several token
   formats.

Results unchanged: the rebuilt harness produces identical handshake bytes, the six original
profiles' model rows are identical, and QA reports ALL CHECKS PASSED.
