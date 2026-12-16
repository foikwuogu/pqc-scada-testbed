#!/usr/bin/env bash
# Older-stack comparison backend: OpenSSL 3.4 (no native ML-KEM/ML-DSA) + liboqs + oqs-provider,
# installed in its own prefix so it never mixes with the main OpenSSL 3.5 stack.
#   common/build_openssl34.sh                 -> /opt/openssl-3.4
#   make -C handshake/src OPENSSL_PREFIX=/opt/openssl-3.4 TARGET=hs_bench34
# Used by: handshake/run_bench.py --backend ossl34 (always with --provider oqs).
set -euo pipefail
PREFIX=${PREFIX34:-/opt/openssl-3.4}
SRC=${SRC:-$HOME/pqc-src}/ossl34
OPENSSL_TAG=${OPENSSL34_TAG:-openssl-3.4.8}
LIBOQS_TAG=${LIBOQS_TAG:-0.16.0}
OQSPROV_TAG=${OQSPROV_TAG:-0.12.0}
JOBS=${JOBS:-$(nproc)}
mkdir -p "$SRC" "$PREFIX"; cd "$SRC"
clone() { [ -d "$2" ] || git clone -q --depth 1 --branch "$1" "$3" "$2"; }
clone "$OPENSSL_TAG" openssl https://github.com/openssl/openssl.git
clone "$LIBOQS_TAG"  liboqs  https://github.com/open-quantum-safe/liboqs.git
clone "$OQSPROV_TAG" oqs-provider https://github.com/open-quantum-safe/oqs-provider.git
if [ ! -x "$PREFIX/bin/openssl" ]; then
  (cd openssl && ./Configure --prefix="$PREFIX" --openssldir="$PREFIX/ssl" --libdir=lib shared no-tests \
     "-Wl,-rpath,$PREFIX/lib" && make -j"$JOBS" >/dev/null && make install_sw install_ssldirs >/dev/null)
fi
cmake -S liboqs -B liboqs/build -GNinja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
  -DOPENSSL_ROOT_DIR="$PREFIX" -DBUILD_SHARED_LIBS=ON -DOQS_BUILD_ONLY_LIB=ON -DOQS_DIST_BUILD=ON \
  -DCMAKE_INSTALL_RPATH="$PREFIX/lib"
cmake --build liboqs/build -j"$JOBS" && cmake --install liboqs/build
cmake -S oqs-provider -B oqs-provider/build -GNinja -DCMAKE_BUILD_TYPE=Release -DOPENSSL_ROOT_DIR="$PREFIX" \
  -Dliboqs_DIR="$PREFIX/lib/cmake/liboqs" -DCMAKE_PREFIX_PATH="$PREFIX" -DCMAKE_INSTALL_RPATH="$PREFIX/lib"
cmake --build oqs-provider/build -j"$JOBS"
mkdir -p "$PREFIX/lib/ossl-modules"
install -m 0755 oqs-provider/build/lib/oqsprovider.so "$PREFIX/lib/ossl-modules/"
cat > "$PREFIX/ssl/openssl-oqs.cnf" <<CNF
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
echo "OpenSSL 3.4 + oqs-provider installed in $PREFIX"
