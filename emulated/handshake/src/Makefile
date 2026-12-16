# OPENSSL_PREFIX: an OpenSSL >= 3.5 install (default: the one built by common/build_stack.sh)
OPENSSL_PREFIX ?= $(or $(PQC_PREFIX),/opt/pqc)
CFLAGS ?= -O2 -Wall -Wextra
TARGET ?= hs_bench
$(TARGET): hs_bench.c
	$(CC) $(CFLAGS) -I$(OPENSSL_PREFIX)/include -o $@ $< -L$(OPENSSL_PREFIX)/lib -Wl,-rpath,$(OPENSSL_PREFIX)/lib -lssl -lcrypto
clean:
	rm -f hs_bench hs_bench34
