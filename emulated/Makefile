# PQC SCADA testbed: one-command targets. Run from the repository root.
#   make deps      build OpenSSL 3.5 + liboqs/oqs-provider + patched OpenDNP3 into $(PQC_PREFIX) (~15 min)
#   make build     hs_bench, DNP3 master/outstation, Python venv
#   make certs     ECDSA P-256 / ML-DSA-44 / ML-DSA-65 PKIs in certs/
#   make smoke     loopback check of every protocol x key exchange x certificate (no root)
#   make quick     ~10 min run over two links (root)
#   make all       full experiment + summaries + figures + Zenodo package (root, ~3 h)
#   make figures   redraw figures from results/
#   make zenodo    rebuild dist/ data package from results/
PQC_PREFIX ?= /opt/pqc
export PQC_PREFIX
PY := .venv/bin/python
ENV := . common/env.sh &&

.PHONY: deps build certs smoke quick all figures summaries zenodo clean check ossl34
deps:
	common/build_stack.sh
build: handshake/src/hs_bench scada/dnp3/build/dnp3-master .venv/.stamp
handshake/src/hs_bench: handshake/src/hs_bench.c
	$(MAKE) -C handshake/src OPENSSL_PREFIX=$(PQC_PREFIX)
scada/dnp3/build/dnp3-master: scada/dnp3/master.cpp scada/dnp3/outstation.cpp scada/dnp3/common.h
	cmake -S scada/dnp3 -B scada/dnp3/build -GNinja -DPQC_PREFIX=$(PQC_PREFIX) && cmake --build scada/dnp3/build
.venv/.stamp: requirements.txt
	python3 -m venv .venv && $(PY) -m pip install -q -r requirements.txt && touch .venv/.stamp
certs: certs/mldsa65/server.crt
# optional older backend for the comparison: OpenSSL 3.4 + liboqs + oqs-provider in $(PQC_PREFIX34)
PQC_PREFIX34 ?= /opt/openssl-3.4
ossl34:
	[ -x $(PQC_PREFIX34)/bin/openssl ] || PREFIX34=$(PQC_PREFIX34) common/build_openssl34.sh
	$(MAKE) -C handshake/src OPENSSL_PREFIX=$(PQC_PREFIX34) TARGET=hs_bench34
	[ -f certs-oqs34/mldsa65/server.crt ] || OQS_NAMES=1 OPENSSL=$(PQC_PREFIX34)/bin/openssl \
	  OPENSSL_CONF=$(PQC_PREFIX34)/ssl/openssl-oqs.cnf OPENSSL_MODULES=$(PQC_PREFIX34)/lib/ossl-modules \
	  LD_LIBRARY_PATH=$(PQC_PREFIX34)/lib common/make_certs.sh certs-oqs34
certs/mldsa65/server.crt:
	$(ENV) common/make_certs.sh certs
smoke: build certs
	CONNECTS=3 POLLS=2 scada/run_local_matrix.sh
quick: build certs
	$(ENV) QUICK=1 OUT=results-quick scripts/run_all.sh
all: build certs
	$(ENV) scripts/run_all.sh
summaries:
	$(PY) handshake/summarize.py results/handshake && $(PY) scada/summarize_scada.py results/scada
figures:
	$(PY) analysis/make_figures.py --results results --out results/figures
zenodo:
	scripts/package_zenodo.sh results
check:
	$(PY) -m py_compile common/linkemu.py handshake/*.py scada/*.py scada/modbus/*.py analysis/*.py
	bash -n common/*.sh scripts/*.sh scada/*.sh
clean:
	rm -rf handshake/src/hs_bench scada/dnp3/build results-quick dist
