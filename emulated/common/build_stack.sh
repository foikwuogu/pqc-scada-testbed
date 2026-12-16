#!/usr/bin/env bash
# Build the whole software stack into $PREFIX (default /opt/pqc):
#   1. OpenSSL 3.5 LTS       native ML-KEM, ML-DSA, X25519MLKEM768 (the backend for all results)
#   2. liboqs + oqs-provider optional extras (composite certs, other hybrids; hs_bench --provider oqs)
#   3. OpenDNP3 3.1.2        patched for TLS group/sigalg selection and TCP_NODELAY (scada/patches/)
# Versions are pinned below; override with environment variables.
#   SKIP_OPENSSL=1  use an existing OpenSSL >= 3.5 at $PREFIX (e.g. Debian 13 / Pi OS Trixie: PREFIX=/usr)
#   SKIP_OQS=1      do not build liboqs/oqs-provider
#   SKIP_DNP3=1     do not build OpenDNP3 (handshake benchmark only)
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PREFIX=${PREFIX:-/opt/pqc}
SRC=${SRC:-$HOME/pqc-src}
OPENSSL_TAG=${OPENSSL_TAG:-openssl-3.5.10}
LIBOQS_TAG=${LIBOQS_TAG:-0.16.0}     # oqs-provider 0.12.0 does not compile against liboqs 0.17.0 (MQOM renames)
OQSPROV_TAG=${OQSPROV_TAG:-0.12.0}
OPENDNP3_TAG=${OPENDNP3_TAG:-3.1.2}
JOBS=${JOBS:-$(nproc)}
mkdir -p "$SRC" "$PREFIX"; cd "$SRC"

clone() { [ -d "$2" ] || git clone -q --depth 1 --branch "$1" "$3" "$2"; }

# 1. OpenSSL (shared, rpath so binaries find these libs, not the system OpenSSL)
if [ -z "${SKIP_OPENSSL:-}" ] && [ ! -x "$PREFIX/bin/openssl" ]; then
  clone "$OPENSSL_TAG" openssl https://github.com/openssl/openssl.git
  cd "$SRC/openssl"
  ./Configure --prefix="$PREFIX" --openssldir="$PREFIX/ssl" --libdir=lib \
    shared no-tests "-Wl,-rpath,$PREFIX/lib"
  make -j"$JOBS" >/dev/null && make install_sw install_ssldirs >/dev/null
  cd "$SRC"
fi
mkdir -p "$PREFIX/ssl" "$PREFIX/lib/ossl-modules"

# 2. liboqs + oqs-provider (optional)
if [ -z "${SKIP_OQS:-}" ]; then
  clone "$LIBOQS_TAG"  liboqs       https://github.com/open-quantum-safe/liboqs.git
  clone "$OQSPROV_TAG" oqs-provider https://github.com/open-quantum-safe/oqs-provider.git
  cmake -S liboqs -B liboqs/build -GNinja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" -DOPENSSL_ROOT_DIR="$PREFIX" \
    -DBUILD_SHARED_LIBS=ON -DOQS_BUILD_ONLY_LIB=ON -DOQS_DIST_BUILD=ON -DCMAKE_INSTALL_RPATH="$PREFIX/lib"
  cmake --build liboqs/build -j"$JOBS" && cmake --install liboqs/build
  cmake -S oqs-provider -B oqs-provider/build -GNinja -DCMAKE_BUILD_TYPE=Release \
    -DOPENSSL_ROOT_DIR="$PREFIX" -Dliboqs_DIR="$PREFIX/lib/cmake/liboqs" \
    -DCMAKE_PREFIX_PATH="$PREFIX" -DCMAKE_INSTALL_RPATH="$PREFIX/lib"
  cmake --build oqs-provider/build -j"$JOBS"
  install -m 0755 oqs-provider/build/lib/oqsprovider.so "$PREFIX/lib/ossl-modules/"
fi

# openssl.cnf variants: native only (default for all results) and native + oqs-provider
printf 'openssl_conf = openssl_init\n[openssl_init]\nproviders = provider_sect\n[provider_sect]\ndefault = default_sect\n[default_sect]\nactivate = 1\n' \
  > "$PREFIX/ssl/openssl-native.cnf"
cat > "$PREFIX/ssl/openssl-pqc.cnf" <<CNF
openssl_conf = openssl_init
[openssl_init]
providers = provider_sect
[provider_sect]
default = default_sect
oqsprovider = oqsprovider_sect
[default_sect]
activate = 1
[oqsprovider_sect]
activate = 1
module = $PREFIX/lib/ossl-modules/oqsprovider.so
CNF

# 3. patched OpenDNP3. Its dependencies are fetched with git at pinned commits,
#    because GitHub archive downloads can be blocked behind proxies.
if [ -z "${SKIP_DNP3:-}" ]; then
  PATCH="$REPO/scada/patches/opendnp3-3.1.2-pqc.patch"
  clone "$OPENDNP3_TAG" opendnp3 https://github.com/dnp3/opendnp3.git
  clone asio-1-16-0 asio-1.16.0 https://github.com/chriskohlhoff/asio.git
  for x in exe4cpp:fb878a4de598ba9d6e4338afebf83f96e03af1b8 ser4cpp:3c449734dc530a8f465eb0982de29165cc4e23d5; do
    n=${x%%:*}; c=${x#*:}
    [ -d "$n" ] || { git init -q "$n" && git -C "$n" fetch -q --depth 1 "https://github.com/automatak/$n.git" "$c" && git -C "$n" checkout -q FETCH_HEAD; }
  done
  if git -C opendnp3 apply --check "$PATCH" 2>/dev/null; then git -C opendnp3 apply "$PATCH"
  elif ! git -C opendnp3 apply --reverse --check "$PATCH" 2>/dev/null; then echo "patch does not apply" >&2; exit 1; fi
  cmake -S opendnp3 -B opendnp3/build -GNinja -DDNP3_TLS=ON -DCMAKE_BUILD_TYPE=Release \
    -DOPENSSL_ROOT_DIR="$PREFIX" -DCMAKE_INSTALL_PREFIX="$PREFIX" -DCMAKE_INSTALL_RPATH="$PREFIX/lib" \
    -DFETCHCONTENT_SOURCE_DIR_ASIO="$SRC/asio-1.16.0" -DFETCHCONTENT_SOURCE_DIR_EXE4CPP="$SRC/exe4cpp" \
    -DFETCHCONTENT_SOURCE_DIR_SER4CPP="$SRC/ser4cpp"
  cmake --build opendnp3/build -j"$JOBS" && cmake --install opendnp3/build
fi
echo "Stack installed in $PREFIX. Next: make build (or: source common/env.sh)"
