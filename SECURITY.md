# Security policy

This repository is a research test bed. It generates throw-away test PKI (`certs/`, git-ignored;
private keys are written with mode 0600) and runs TLS servers that listen only for the duration
of a measurement, inside network namespaces or on loopback. Do not reuse its keys or certificates
for anything else, and do not expose `pqbench server`, `dnp3-outstation` or `rtu.py` to an
untrusted network.

Automated checks on every push and pull request (`.github/workflows/ci.yml`): build with
warnings as errors, AddressSanitizer + UndefinedBehaviorSanitizer runs of the handshake harness
and the link model, gitleaks over the full history, shellcheck, bandit, cppcheck, pip-audit and
npm audit. Dependabot proposes dependency updates weekly.

Publishing scripts (`scripts/`) read tokens only from environment variables; they never write a
token to disk, never put one on a command line or in a URL, and never print one.

Report a vulnerability privately to the maintainer (see `CITATION.cff`) rather than in a public
issue.
