#!/usr/bin/env bash
# Create a client/server network-namespace pair for one link.
#   netns_setup.sh up   <tag>    -> namespaces <tag>-cli and <tag>-srv
#   netns_setup.sh tun  <tag>    -> after linkemu.py has created emu0 in both, address them
#   netns_setup.sh down <tag>
# Addresses: master (client) 10.9.0.1, RTU (server) 10.9.0.2, point-to-point.
set -euo pipefail
cmd=$1; tag=$2; C=$tag-cli; S=$tag-srv
case $cmd in
  up)
    ip netns add $C; ip netns add $S
    ip -n $C link set lo up; ip -n $S link set lo up ;;
  tun)
    ip -n $C addr add 10.9.0.1 peer 10.9.0.2 dev emu0; ip -n $C link set emu0 up mtu 1500
    ip -n $S addr add 10.9.0.2 peer 10.9.0.1 dev emu0; ip -n $S link set emu0 up mtu 1500 ;;
  down)
    ip netns del $C 2>/dev/null || true; ip netns del $S 2>/dev/null || true ;;
esac
