# OPENSSL_PREFIX points at an OpenSSL >= 3.5 install (headers + libs).
# If `openssl version` on your system reports 3.5 or newer, the system OpenSSL is enough:
#   make OPENSSL_PREFIX=/usr
OPENSSL_PREFIX ?= /usr
OPENSSL_LIB ?= $(OPENSSL_PREFIX)/lib
CFLAGS ?= -O2 -Wall -Wextra
all: bin/pqbench bin/linksim
.PHONY: all clean data
bin/pqbench: code/pqbench.c
	mkdir -p bin
	$(CC) $(CFLAGS) -I$(OPENSSL_PREFIX)/include $< -o $@ -L$(OPENSSL_LIB) -Wl,-rpath,$(OPENSSL_LIB) -lssl -lcrypto
bin/linksim: code/linksim.c
	mkdir -p bin
	$(CC) -O3 -march=native -Wall $< -o $@ -lm
clean:
	rm -rf bin

# Full Phase A pipeline (draft outputs). Add FINAL=--final after verification.
FINAL ?=
data: all
	./code/01_run_phaseA.sh
	python3 code/02_build.py
	./code/03_run_linkmodel.sh
	python3 code/04_qa.py
	python3 code/09_frame_check.py
	./code/08_cpu_sensitivity.sh
	python3 code/05_figures.py $(FINAL)
	python3 code/07_phaseB_summary.py $(FINAL)
	python3 code/10_phaseC_summary.py $(FINAL)
	python3 code/11_sensitivity.py $(FINAL)
	node code/06_manuscript.js $(FINAL)
