#!/usr/bin/env bash
# Two-host Phase B (laptop = SCADA master, Raspberry Pi = outstation): shape THIS host's
# outgoing traffic on one interface to a link profile. Run on both machines:
#   laptop: sudo phaseB/shape_host.sh eth0 radio-9k6 fwd 1     (master -> outstation direction)
#   Pi:     sudo phaseB/shape_host.sh eth0 radio-9k6 rev 1     (outstation -> master direction)
#   undo:   sudo tc qdisc del dev eth0 root
set -euo pipefail
cd "$(dirname "$0")/.."
IF="$1"; P="$2"; DIR="$3"; LOSS="${4:-0}"
col=$([ "$DIR" = fwd ] && echo 2 || echo 3)
rate=$(awk -F, -v n="$P" -v c="$col" 'NR>1 && $1==n {print $c}' code/link_profiles.csv)
owd=$(awk -F, -v n="$P" 'NR>1 && $1==n {print $4}' code/link_profiles.csv)
[ -n "$rate" ] || { echo "unknown profile $P"; exit 1; }
tc qdisc replace dev "$IF" root netem rate "${rate}bit" delay "${owd}ms" loss "${LOSS}%" limit 10000
tc qdisc show dev "$IF"
