# Whole testbed in one image: handshake benchmark + DNP3/TLS (OpenDNP3) + Modbus/TLS (pymodbus).
# Works the same on macOS (Intel or Apple Silicon) and Windows 11 with Docker Desktop, and on Linux.
#   docker build -f docker/Dockerfile -t pqc-scada-testbed .
#   docker run --rm --privileged -v "$PWD/results:/testbed/results" pqc-scada-testbed            # full run, ~3 h
#   docker run --rm --privileged -v "$PWD/results-quick:/testbed/results" -e QUICK=1 pqc-scada-testbed
#   docker run --rm -it --privileged pqc-scada-testbed bash                                     # explore
# --privileged lets the container create network namespaces and TUN devices for the link emulator.
FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential cmake ninja-build git ca-certificates iproute2 perl time zip \
      python3 python3-venv python3-pip \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /testbed
ENV PQC_PREFIX=/opt/pqc SRC=/opt/src
# 1. the stack (cached layer: only rebuilt when the build script or the OpenDNP3 patch change)
COPY common/build_stack.sh common/
COPY scada/patches scada/patches
RUN common/build_stack.sh && rm -rf /opt/src
# 2. Python packages
COPY requirements.txt .
RUN python3 -m venv .venv && .venv/bin/pip install --no-cache-dir -r requirements.txt && touch .venv/.stamp
# 2b. optional older backend for the OpenSSL 3.4 + oqs-provider comparison (--build-arg WITH_OSSL34=0 to skip)
ARG WITH_OSSL34=1
COPY common/build_openssl34.sh common/
RUN if [ "$WITH_OSSL34" = 1 ]; then common/build_openssl34.sh && rm -rf /opt/src; fi
# 3. the testbed itself
COPY . .
RUN make build certs && if [ -x /opt/openssl-3.4/bin/openssl ]; then make ossl34; fi
ENV LD_LIBRARY_PATH=/opt/pqc/lib OPENSSL_MODULES=/opt/pqc/lib/ossl-modules \
    OPENSSL_CONF=/opt/pqc/ssl/openssl-native.cnf PATH=/opt/pqc/bin:$PATH \
    DIST=/testbed/results/dist
CMD ["scripts/run_all.sh"]
