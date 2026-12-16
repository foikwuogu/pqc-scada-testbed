#!/usr/bin/env bash
# Build the real SCADA stacks used by scada/ (Phase C) against an OpenSSL >= 3.5 install:
#   1. OpenDNP3 3.1.2, patched (scada/patches/) for TLS 1.3 group / signature-algorithm selection,
#      TCP_NODELAY and leaf+intermediate chains. OpenDNP3 is archived upstream (EOL 2022); it is
#      kept because it is the reference open DNP3 stack with TLS support.
#   2. Optional (WITH_OQS=1): liboqs + oqs-provider, for algorithms OpenSSL does not ship natively
#      (composite / hybrid certificates such as p256_mldsa44). OpenSSL >= 3.5 already provides
#      ML-KEM, ML-DSA and X25519MLKEM768 natively, so every result in this repository uses the
#      native implementation; oqs-provider disables its own ML-KEM / ML-DSA on OpenSSL >= 3.5.
#   3. The DNP3 master / outstation programs in scada/dnp3, into bin/.
#
# Usage:  scada/build_opendnp3.sh                       # OPENSSL_PREFIX=/usr by default
#         OPENSSL_PREFIX=/opt/openssl scada/build_opendnp3.sh
# Python side (pymodbus): python3 -m pip install -r requirements.txt
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
OPENSSL_PREFIX=${OPENSSL_PREFIX:-/usr}
PREFIX=${PREFIX:-$REPO/.stack}            # where OpenDNP3 (and optional oqs-provider) are installed
SRC=${SRC:-$REPO/.stack-src}
OPENDNP3_TAG=${OPENDNP3_TAG:-3.1.2}
LIBOQS_TAG=${LIBOQS_TAG:-0.16.0}          # oqs-provider 0.12.0 does not compile against liboqs 0.17.0
OQSPROV_TAG=${OQSPROV_TAG:-0.12.0}
JOBS=${JOBS:-$(nproc)}
GEN=$(command -v ninja >/dev/null && echo Ninja || echo "Unix Makefiles")
mkdir -p "$SRC" "$PREFIX" "$REPO/bin"; cd "$SRC"

clone() { [ -d "$2" ] || git clone -q --depth 1 --branch "$1" "$3" "$2"; }
fetch_commit() {  # name commit url: dependency pinned to an exact commit
  [ -d "$1" ] || { git init -q "$1" && git -C "$1" fetch -q --depth 1 "$3" "$2" && git -C "$1" checkout -q FETCH_HEAD; }
  [ "$(git -C "$1" rev-parse HEAD)" = "$2" ] || { echo "$1: unexpected commit" >&2; exit 1; }
}

# 1. patched OpenDNP3 (dependencies fetched with git at pinned commits)
if [ ! -f "$PREFIX/lib/cmake/opendnp3-export.cmake" ]; then
  PATCH="$REPO/scada/patches/opendnp3-3.1.2-pqc.patch"
  clone "$OPENDNP3_TAG" opendnp3 https://github.com/dnp3/opendnp3.git
  clone asio-1-16-0 asio-1.16.0 https://github.com/chriskohlhoff/asio.git
  fetch_commit exe4cpp fb878a4de598ba9d6e4338afebf83f96e03af1b8 https://github.com/automatak/exe4cpp.git
  fetch_commit ser4cpp 3c449734dc530a8f465eb0982de29165cc4e23d5 https://github.com/automatak/ser4cpp.git
  if git -C opendnp3 apply --check "$PATCH" 2>/dev/null; then git -C opendnp3 apply "$PATCH"
  elif ! git -C opendnp3 apply --reverse --check "$PATCH" 2>/dev/null; then echo "patch does not apply" >&2; exit 1; fi
  cmake -S opendnp3 -B opendnp3/build -G "$GEN" -DDNP3_TLS=ON -DCMAKE_BUILD_TYPE=Release \
    -DOPENSSL_ROOT_DIR="$OPENSSL_PREFIX" -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_INSTALL_RPATH="$PREFIX/lib;$OPENSSL_PREFIX/lib" \
    -DFETCHCONTENT_SOURCE_DIR_ASIO="$SRC/asio-1.16.0" -DFETCHCONTENT_SOURCE_DIR_EXE4CPP="$SRC/exe4cpp" \
    -DFETCHCONTENT_SOURCE_DIR_SER4CPP="$SRC/ser4cpp"
  cmake --build opendnp3/build -j"$JOBS" && cmake --install opendnp3/build
fi

# 2. optional liboqs + oqs-provider
if [ "${WITH_OQS:-0}" = 1 ] && [ ! -f "$PREFIX/lib/ossl-modules/oqsprovider.so" ]; then
  clone "$LIBOQS_TAG"  liboqs       https://github.com/open-quantum-safe/liboqs.git
  clone "$OQSPROV_TAG" oqs-provider https://github.com/open-quantum-safe/oqs-provider.git
  cmake -S liboqs -B liboqs/build -G "$GEN" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DOPENSSL_ROOT_DIR="$OPENSSL_PREFIX" -DBUILD_SHARED_LIBS=ON -DOQS_BUILD_ONLY_LIB=ON -DOQS_DIST_BUILD=ON \
    -DCMAKE_INSTALL_RPATH="$PREFIX/lib"
  cmake --build liboqs/build -j"$JOBS" && cmake --install liboqs/build
  cmake -S oqs-provider -B oqs-provider/build -G "$GEN" -DCMAKE_BUILD_TYPE=Release \
    -DOPENSSL_ROOT_DIR="$OPENSSL_PREFIX" -Dliboqs_DIR="$PREFIX/lib/cmake/liboqs" -DCMAKE_INSTALL_RPATH="$PREFIX/lib"
  cmake --build oqs-provider/build -j"$JOBS"
  mkdir -p "$PREFIX/lib/ossl-modules"; install -m 0755 oqs-provider/build/lib/oqsprovider.so "$PREFIX/lib/ossl-modules/"
fi

# 3. DNP3 master / outstation
cmake -S "$REPO/scada/dnp3" -B "$SRC/dnp3-apps" -G "$GEN" -DCMAKE_BUILD_TYPE=Release \
  -DSTACK_PREFIX="$PREFIX" -DOPENSSL_ROOT_DIR="$OPENSSL_PREFIX"
cmake --build "$SRC/dnp3-apps" -j"$JOBS"
install -m 0755 "$SRC/dnp3-apps/dnp3-master" "$SRC/dnp3-apps/dnp3-outstation" "$REPO/bin/"
echo "built bin/dnp3-master and bin/dnp3-outstation (OpenDNP3 $OPENDNP3_TAG, OpenSSL at $OPENSSL_PREFIX)"
