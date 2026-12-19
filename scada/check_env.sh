#!/usr/bin/env bash
# Preflight for the Phase C netem runs: checks every piece run_cell_userns.sh needs and says how to
# fix what is missing. Works on a Linux host and inside the Docker container (docker/).
# Usage: scada/check_env.sh        exit status 0 = ready for shaped (netem) runs
cd "$(dirname "$0")/.." || exit 1
ok=1
pass() { printf '  [ok]   %s\n' "$1"; }
fail() { printf '  [FAIL] %s\n         fix: %s\n' "$1" "$2"; ok=0; }
in_docker() { [ -f /.dockerenv ]; }
echo "Phase C environment check ($(uname -s) $(uname -r), $(uname -m))"

for t in ip tc unshare nsenter python3; do
  command -v "$t" >/dev/null && pass "$t found" || fail "$t missing" "sudo apt install iproute2 util-linux python3"
done
[ -x /usr/bin/time ] && pass "GNU time found (CPU / peak RSS)" || fail "GNU time missing (CPU and memory columns will be null)" "sudo apt install time"

v=$(openssl version 2>/dev/null | awk '{print $2}')
case "$v" in 3.[5-9]*|[4-9]*) pass "openssl $v (>= 3.5)";; *) fail "openssl ${v:-missing} is older than 3.5" "build OpenSSL 3.6.1 (phaseB/README.md) and put its bin/ first on PATH, or use Docker";; esac
pv=$(python3 -c 'import ssl; print(ssl.OPENSSL_VERSION.split()[1])' 2>/dev/null)
case "$pv" in 3.[5-9]*|[4-9]*) pass "python ssl uses OpenSSL $pv";; *) fail "python ssl uses OpenSSL ${pv:-?} (< 3.5, Modbus/TLS cannot use ML-KEM / ML-DSA)" "export LD_LIBRARY_PATH=<your OpenSSL 3.6 prefix>/lib, or use Docker";; esac
python3 -c 'import pymodbus' 2>/dev/null && pass "pymodbus installed" || fail "pymodbus missing" "python3 -m pip install -r requirements.txt"
for b in bin/pqbench bin/dnp3-master bin/dnp3-outstation; do
  [ -x "$b" ] && pass "$b built" || fail "$b missing" "make OPENSSL_PREFIX=<prefix> && OPENSSL_PREFIX=<prefix> scada/build_opendnp3.sh"
done

# network namespace + veth + netem, exactly as run_cell_userns.sh uses them
if [ "$(id -u)" = 0 ] && unshare -n true 2>/dev/null; then NS=(unshare -n); pass "network namespaces (as root)"
elif unshare -rn true 2>/dev/null; then NS=(unshare -rn); pass "network namespaces (unprivileged user namespace)"
else
  NS=()
  if in_docker; then fail "cannot create network namespaces in this container" "start it with --privileged (docker compose does this)"
  elif [ "$(cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns 2>/dev/null)" = 1 ]; then
    fail "Ubuntu blocks unprivileged user namespaces (AppArmor)" "sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0   (or run the scripts with sudo)"
  else fail "cannot create network namespaces" "run with sudo, or enable unprivileged user namespaces"; fi
fi
if [ ${#NS[@]} -gt 0 ]; then
  out=$("${NS[@]}" sh -c 'ip link set lo up && ip link add pqa type veth peer name pqb 2>&1 && echo VETH_OK;
         tc qdisc add dev lo root netem delay 5ms rate 1mbit loss 1% 2>&1 && echo NETEM_OK' 2>&1)
  case "$out" in *VETH_OK*) pass "veth pairs";; *) fail "veth pairs not supported by this kernel" "use a Linux kernel with CONFIG_VETH (any desktop distro, WSL2, Docker Desktop)";; esac
  if [[ "$out" == *NETEM_OK* ]]; then pass "tc netem (sch_netem)"
  else
    hint="sudo modprobe sch_netem"
    in_docker && hint="load netem in the kernel that runs Docker, then run check again. Linux: sudo modprobe sch_netem. Windows: in the Ubuntu (WSL2) terminal run  sudo modprobe sch_netem  (WSL2 and Docker Desktop share one kernel). macOS: use an Ubuntu VM (Multipass), see docs/RUN_ANYWHERE.md"
    fail "tc netem not available ($(echo "$out" | grep -v _OK | head -1))" "$hint"
  fi
fi
echo
if [ "$ok" = 1 ]; then echo "READY: shaped (netem) runs will work."; exit 0; fi
echo "NOT READY for netem runs. Loopback runs (PQ_SHAPE=0) may still work."; exit 1
