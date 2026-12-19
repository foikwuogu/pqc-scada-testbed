#!/usr/bin/env python3
"""
linkemu.py - a small user-space link emulator, used where the kernel has no
tc netem (some containers and cloud VMs). On a normal Linux host or a
Raspberry Pi, prefer common/netem.sh, which applies the same profile with
tc netem + tbf.

Topology (created by netns_setup.sh):

    netns <cli>                      netns <srv>
    tun device 10.9.0.1  <==[linkemu]==>  tun device 10.9.0.2

linkemu holds one TUN device in each namespace and forwards every IP packet
between them through a model of the link, per direction:

  * random loss (independent per packet, like netem "loss X%"),
    optionally Gilbert-Elliott bursty loss
  * serialisation at a fixed rate (like tbf / netem "rate")
  * fixed one-way delay plus uniform jitter (packets are not reordered,
    like netem with a rate limit)
  * a per-packet airtime overhead (models radio preamble/keying/MAC time)
  * a drop-tail queue limit in bytes
  * half-duplex mode: both directions share one channel (narrowband radio)
  * optional per-packet link-layer framing bytes (profile "l2_bytes")
  * optional "loss after airtime" (profile "loss_after_tx": true): a lost packet still
    occupies the channel, as a frame lost on a real radio does (netem and the default
    here drop before the rate limiter, so a lost packet costs no airtime)
  * --ge-burst B: simple Gilbert bursty loss with the --loss mean and mean burst length B

It counts IP bytes and packets per TCP flow (keyed by the client port) and
writes them to a CSV at exit, so the benchmark can report true bytes on the
wire, including TCP/IP headers and retransmissions.
"""
import argparse
import csv
import fcntl
import heapq
import json
import os
import random
import selectors
import signal
import struct
import sys
import time

TUNSETIFF = 0x400454CA
IFF_TUN = 0x0001
IFF_NO_PI = 0x1000


def open_tun_in_netns(netns, name):
    """Open /dev/net/tun inside a named network namespace and return the fd."""
    own = os.open("/proc/self/ns/net", os.O_RDONLY)
    target = os.open(f"/run/netns/{netns}", os.O_RDONLY)
    try:
        os.setns(target, os.CLONE_NEWNET)
        fd = os.open("/dev/net/tun", os.O_RDWR | os.O_NONBLOCK)
        fcntl.ioctl(fd, TUNSETIFF, struct.pack("16sH", name.encode(), IFF_TUN | IFF_NO_PI))
    finally:
        os.setns(own, os.CLONE_NEWNET)
        os.close(own)
        os.close(target)
    return fd


class Direction:
    def __init__(self, name, rate_bps, delay_ms, jitter_ms, loss, queue_bytes,
                 overhead_ms, ge, rng, l2_bytes=0, loss_after_tx=False):
        self.name = name
        self.rate = rate_bps
        self.delay = delay_ms / 1000.0
        self.jitter = jitter_ms / 1000.0
        self.loss = loss
        self.qlimit = queue_bytes
        self.overhead = overhead_ms / 1000.0
        self.ge = ge  # None or dict(p, r, h, k) Gilbert-Elliott
        self.ge_bad = False
        self.rng = rng
        self.l2 = l2_bytes
        self.loss_after_tx = loss_after_tx
        self.busy_until = 0.0  # replaced by a shared object in half-duplex mode
        self.queued = 0
        self.last_arrival = 0.0
        self.sent = self.dropped_loss = self.dropped_queue = 0

    def lost(self):
        if self.ge:
            # state transition, then loss draw in the current state
            if self.ge_bad:
                if self.rng.random() < self.ge["r"]:
                    self.ge_bad = False
            else:
                if self.rng.random() < self.ge["p"]:
                    self.ge_bad = True
            p_loss = (1 - self.ge["h"]) if self.ge_bad else (1 - self.ge["k"])
            return self.rng.random() < p_loss
        return self.loss > 0 and self.rng.random() < self.loss


class Channel:
    """Shared busy time, for half-duplex links."""
    def __init__(self):
        self.busy_until = 0.0


def flow_key(pkt, server_ports):
    """Return (client_port, dir) for TCP/IPv4 packets, else None."""
    if len(pkt) < 20 or pkt[0] >> 4 != 4 or pkt[9] != 6:
        return None
    ihl = (pkt[0] & 0x0F) * 4
    if len(pkt) < ihl + 4:
        return None
    sport, dport = struct.unpack("!HH", pkt[ihl:ihl + 4])
    if dport in server_ports:
        return sport, "c2s"
    if sport in server_ports:
        return dport, "s2c"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cli-ns", required=True)
    ap.add_argument("--srv-ns", required=True)
    ap.add_argument("--cli-tun", default="emu0")
    ap.add_argument("--srv-tun", default="emu0")
    ap.add_argument("--profile", required=True, help="profiles.json")
    ap.add_argument("--name", required=True, help="profile name")
    ap.add_argument("--loss", type=float, default=None, help="override loss %% (both directions)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ge-burst", type=float, default=0.0,
                    help="with --loss: Gilbert bursty loss, mean burst length in packets (> 1)")
    ap.add_argument("--server-ports", default="4431,4432,4433,4434,4435,4436")
    ap.add_argument("--flows-out", default=None, help="CSV of per-flow wire bytes")
    ap.add_argument("--ready-file", default=None)
    a = ap.parse_args()

    prof = json.load(open(a.profile))["profiles"][a.name]
    rng = random.Random(a.seed)

    def mk(dirname, key):
        d = prof[key]
        loss = d.get("loss_pct", 0.0) if a.loss is None else a.loss
        ge = prof.get("gilbert_elliott") if a.loss is None else None
        if a.loss is not None and a.ge_burst > 1 and loss > 0:
            # simple Gilbert: every packet lost in the bad state, none in the good state;
            # stationary loss = p / (p + r) = loss, mean burst = 1 / r
            r = 1.0 / a.ge_burst
            ge = {"p": r * (loss / 100.0) / (1 - loss / 100.0), "r": r, "h": 0.0, "k": 1.0}
        return Direction(dirname, d["rate_kbit"] * 1000.0, d["delay_ms"], d.get("jitter_ms", 0.0),
                         loss / 100.0, prof.get("queue_bytes", 64000),
                         prof.get("per_packet_overhead_ms", 0.0), ge, rng,
                         prof.get("l2_bytes", 0), bool(prof.get("loss_after_tx", False)))

    up = mk("c2s", "master_to_rtu")    # client (master) -> server (RTU)
    down = mk("s2c", "rtu_to_master")  # server (RTU) -> client (master)
    if prof.get("half_duplex"):
        ch = Channel()
    else:
        ch = None
    # each direction gets its own busy clock unless half duplex
    clocks = {"c2s": ch or Channel(), "s2c": ch or Channel()}

    fd_c = open_tun_in_netns(a.cli_ns, a.cli_tun)
    fd_s = open_tun_in_netns(a.srv_ns, a.srv_tun)
    if a.ready_file:
        open(a.ready_file, "w").write("ready\n")

    server_ports = {int(p) for p in a.server_ports.split(",")}
    flows = {}  # client_port -> counters
    heap = []   # (deliver_time, seq, out_fd, pkt, direction)
    seq = 0
    sel = selectors.DefaultSelector()
    sel.register(fd_c, selectors.EVENT_READ, ("c2s", up, fd_s))
    sel.register(fd_s, selectors.EVENT_READ, ("s2c", down, fd_c))

    stop = False

    def on_sig(*_):
        nonlocal stop
        stop = True
    signal.signal(signal.SIGTERM, on_sig)
    signal.signal(signal.SIGINT, on_sig)

    while not stop:
        now = time.monotonic()
        timeout = None
        if heap:
            timeout = max(0.0, heap[0][0] - now)
        for key, _ in sel.select(timeout if timeout is not None else 0.5):
            dname, d, out_fd = key.data
            while True:
                try:
                    pkt = os.read(key.fd, 65535)
                except BlockingIOError:
                    break
                now = time.monotonic()
                fk = flow_key(pkt, server_ports)
                if fk:
                    f = flows.setdefault(fk[0], {"c2s_pkts": 0, "c2s_bytes": 0, "s2c_pkts": 0,
                                                 "s2c_bytes": 0, "c2s_lost": 0, "s2c_lost": 0,
                                                 "c2s_qdrop": 0, "s2c_qdrop": 0})
                    f[f"{fk[1]}_pkts"] += 1
                    f[f"{fk[1]}_bytes"] += len(pkt)
                lost = d.lost()
                if lost and not d.loss_after_tx:
                    d.dropped_loss += 1
                    if fk:
                        flows[fk[0]][f"{fk[1]}_lost"] += 1
                    continue
                if d.queued + len(pkt) > d.qlimit:
                    d.dropped_queue += 1
                    if fk:
                        flows[fk[0]][f"{fk[1]}_qdrop"] += 1
                    continue
                clk = clocks[dname]
                start = max(now, clk.busy_until)
                tx_end = start + d.overhead + (len(pkt) + d.l2) * 8.0 / d.rate
                clk.busy_until = tx_end
                if lost:  # loss after airtime: the frame used the channel but never arrives
                    d.dropped_loss += 1
                    if fk:
                        flows[fk[0]][f"{fk[1]}_lost"] += 1
                    continue
                arrival = tx_end + d.delay + (rng.uniform(-d.jitter, d.jitter) if d.jitter else 0.0)
                arrival = max(arrival, d.last_arrival)  # no reordering
                d.last_arrival = arrival
                d.queued += len(pkt)
                seq += 1
                heapq.heappush(heap, (arrival, seq, out_fd, pkt, d, tx_end))
        now = time.monotonic()
        while heap and heap[0][0] <= now:
            _, _, out_fd, pkt, d, _ = heapq.heappop(heap)
            d.queued -= len(pkt)
            d.sent += 1
            try:
                os.write(out_fd, pkt)
            except OSError:
                pass

    if a.flows_out:
        with open(a.flows_out, "w", newline="") as fh:
            w = csv.writer(fh)
            cols = ["c2s_pkts", "c2s_bytes", "s2c_pkts", "s2c_bytes", "c2s_lost", "s2c_lost",
                    "c2s_qdrop", "s2c_qdrop"]
            w.writerow(["local_port"] + cols)
            for port, f in sorted(flows.items()):
                w.writerow([port] + [f[c] for c in cols])
    print(json.dumps({"c2s": [up.sent, up.dropped_loss, up.dropped_queue],
                      "s2c": [down.sent, down.dropped_loss, down.dropped_queue]}), file=sys.stderr)


if __name__ == "__main__":
    main()
