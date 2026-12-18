# Phases B and C in one Linux image, so the netem runs work the same on Linux, macOS and Windows:
# OpenSSL 3.6.1 (native ML-KEM / ML-DSA, the version used in Phases A and B), bin/pqbench,
# patched OpenDNP3 3.1.2 (bin/dnp3-master, bin/dnp3-outstation), pymodbus 3.16.3, iproute2 + tc.
#
# Easiest: docker compose (compose.yaml at the repository root), see docs/RUN_ANYWHERE.md
#   docker compose build
#   docker compose run --rm testbed check
#
# The container needs --privileged (compose sets it) to make network namespaces, veth pairs and
# netem queues. netem itself comes from the kernel of the machine that runs the container:
# Linux host, Docker Desktop's VM on macOS, or the WSL2 kernel on Windows.
FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential cmake ninja-build git ca-certificates perl iproute2 time procps kmod \
      python3 python3-venv python3-pip \
    && rm -rf /var/lib/apt/lists/*

# 1. OpenSSL 3.6.1 into /opt/openssl (cached layer). Ubuntu's own libssl is 3.0, which has no
#    ML-KEM / ML-DSA; the same soname lets Python's ssl module load 3.6.1 via LD_LIBRARY_PATH.
ARG OPENSSL_VERSION=3.6.1
RUN git clone -q --depth 1 --branch "openssl-${OPENSSL_VERSION}" https://github.com/openssl/openssl.git /tmp/openssl \
    && cd /tmp/openssl && ./Configure --prefix=/opt/openssl --libdir=lib no-docs no-tests \
    && make -j"$(nproc)" >/dev/null && make install_sw >/dev/null && rm -rf /tmp/openssl
ENV OPENSSL_PREFIX=/opt/openssl LD_LIBRARY_PATH=/opt/openssl/lib PATH=/opt/openssl/bin:$PATH

WORKDIR /testbed
# 2. Python packages (pymodbus for Modbus/TLS; the rest for the summaries)
COPY requirements.txt .
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt
ENV PATH=/opt/venv/bin:$PATH

# 3. patched OpenDNP3 (cached layer: rebuilt only when the build script, patch or DNP3 apps change)
COPY scada/build_opendnp3.sh scada/
COPY scada/patches scada/patches
COPY scada/dnp3 scada/dnp3
RUN sed -i 's/\r$//' scada/build_opendnp3.sh \
    && PREFIX=/opt/stack SRC=/tmp/stack-src scada/build_opendnp3.sh && rm -rf /tmp/stack-src

# 4. the test bed itself. Scripts checked out on Windows may have CRLF line ends: normalise them.
COPY . .
RUN find . -name '*.sh' -o -name '*.py' | xargs sed -i 's/\r$//' \
    && chmod +x docker/entrypoint.sh scada/*.sh phaseB/*.sh code/*.sh \
    && make OPENSSL_PREFIX=/opt/openssl \
    && [ -x bin/dnp3-master ] && [ -x bin/pqbench ] && scada/prep_certs.sh certs
ENTRYPOINT ["docker/entrypoint.sh"]
CMD ["help"]
