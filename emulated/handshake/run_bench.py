#!/usr/bin/env python3
"""
run_bench.py - run the TLS 1.3 handshake matrix over emulated links.

A *cell* is one (profile, loss level). Each cell gets its own pair of network
namespaces joined by the link emulator (common/linkemu.py), one hs_bench
server per certificate type, and N full handshakes for every key-exchange x
certificate combination. Combinations are interleaved in small batches in a
shuffled order, so slow drift on the host does not favour one combination.
Rows from hs_bench are joined with the emulator's per-flow wire counters and
appended to <out>/raw.csv.

  sudo -E handshake/run_bench.py                                   # nominal + loss sweep, all profiles
  sudo -E handshake/run_bench.py --profiles microwave_licensed --sweep '' --n 200 --jobs 1
  sudo -E handshake/run_bench.py --profiles radio_12k5 --n 40 --n-sweep 30

Mitigation / backend runs (RQ4): --variants baseline,resume,fullchain,nagle,initcwnd20,ossl34
runs each listed variant as its own cell at nominal loss (run = "mitigation", column "variant"):
  resume      PSK resumption from a stateless session ticket (hs_bench --resume, both sides)
  fullchain   also send the root CA certificate (OpenSSL's default; --send-root)
  nagle       leave Nagle's algorithm on (no TCP_NODELAY)
  initcwnd20  TCP initial congestion window 20 segments instead of 10 (ip route ... initcwnd 20)
  ossl34      OpenSSL 3.4 + liboqs + oqs-provider instead of OpenSSL 3.5 native (hs_bench34)

Cells run in parallel (--jobs). Low-latency profiles are sensitive to CPU
contention, so run them with --jobs 1 (scripts/run_all.sh does).
Needs root (network namespaces + TUN). Paths are relative to the repository.
"""
import argparse
import concurrent.futures as cf
import csv
import io
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import threading
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALL_KEMS = {"x25519": "X25519", "p256": "secp256r1", "x25519mlkem768": "X25519MLKEM768",
            "mlkem768": "MLKEM768"}
CERTS = ["ecdsa-p256", "mldsa44", "mldsa65"]
PORT0 = 4431
BATCH = 5
SLOW_KBIT = 200   # links slower than this use the *_slow sample sizes

FIELDS = ["profile", "loss_pct", "kem", "cert", "provider", "mtls", "i", "ok", "error",
          "tcp_ms", "tls_ms", "handshake_ms", "app_rtt_ms", "total_ms",
          "cli_cpu_us", "cli_peak_heap", "cli_hs_out", "cli_hs_in",
          "srv_cpu_us", "srv_peak_heap", "srv_hs_out", "srv_hs_in",
          "wire_c2s_pkts", "wire_c2s_bytes", "wire_s2c_pkts", "wire_s2c_bytes",
          "wire_c2s_lost", "wire_s2c_lost", "wire_qdrop",
          "group", "peer_sigalg", "cipher", "resumed", "variant", "backend", "run", "seed", "started_utc"]
VARIANT_FLAGS = {"baseline": [], "resume": ["--resume"], "fullchain": ["--send-root"], "nagle": ["--nagle"],
                 "initcwnd20": [], "ossl34": []}
OSSL34 = os.environ.get("PQC_PREFIX34", "/opt/openssl-3.4")
# oqs-provider's names for the groups (OpenSSL 3.4 has no native ML-KEM)
KEMS_OQS = {"x25519": "X25519", "p256": "secp256r1", "x25519mlkem768": "X25519MLKEM768", "mlkem768": "mlkem768"}


def sh(*argv, check=True):
    """Run one command without a shell (arguments are passed as a list)."""
    return subprocess.run([str(x) for x in argv], check=check)


def run_cell(args, phase, prof, loss, n, tag, seed, log, variant="baseline", only_kems=None):
    """One (profile, loss[, variant]) cell: all KEM x cert combinations, n handshakes each."""
    rows = []
    bench = os.path.join(ROOT, "handshake", "src", "hs_bench")
    certs = args.certs
    env = dict(os.environ)
    prov = ["--provider", args.provider]
    backend = "openssl-3.5-native" if args.provider == "default" else "openssl-3.5+oqs-provider"
    kems = {k: v for k, v in args.kem_map.items() if not only_kems or k in only_kems}
    if variant == "ossl34":
        bench += "34"
        certs = args.certs + "-oqs34"
        prov = ["--provider", "oqs"]
        backend = "openssl-3.4+oqs-provider"
        kems = {k: KEMS_OQS[k] for k in kems}
        env.update(LD_LIBRARY_PATH=f"{OSSL34}/lib", OPENSSL_MODULES=f"{OSSL34}/lib/ossl-modules",
                   OPENSSL_CONF=f"{OSSL34}/ssl/openssl.cnf")
    vflags = VARIANT_FLAGS[variant]
    tmp = tempfile.mkdtemp(prefix=f"hs-{tag}-")
    flows_csv = os.path.join(tmp, "flows.csv")
    ready = os.path.join(tmp, "ready")
    ns = os.path.join(ROOT, "common", "netns_setup.sh")
    sh(ns, "down", tag, check=False)
    sh(ns, "up", tag)
    emu = subprocess.Popen([sys.executable, os.path.join(ROOT, "common", "linkemu.py"),
                            "--cli-ns", f"{tag}-cli", "--srv-ns", f"{tag}-srv",
                            "--profile", args.profiles_file, "--name", prof,
                            "--loss", str(loss), "--seed", str(seed),
                            "--flows-out", flows_csv, "--ready-file", ready],
                           stderr=log)
    for _ in range(200):
        if os.path.exists(ready):
            break
        time.sleep(0.05)
    sh(ns, "tun", tag)
    if variant == "initcwnd20":
        sh("ip", "-n", f"{tag}-cli", "route", "replace", "10.9.0.2", "dev", "emu0", "src", "10.9.0.1", "initcwnd", "20")
        sh("ip", "-n", f"{tag}-srv", "route", "replace", "10.9.0.1", "dev", "emu0", "src", "10.9.0.2", "initcwnd", "20")
    servers = []
    mtls = ["--mtls"] if args.mtls else []
    try:
        for k, cert in enumerate(CERTS):
            d = os.path.join(certs, cert)
            servers.append(subprocess.Popen(
                ["ip", "netns", "exec", f"{tag}-srv", bench, "server", "--port", str(PORT0 + k),
                 "--cert", f"{d}/server.crt", "--key", f"{d}/server.key", "--ca", f"{d}/ca.crt",
                 "--groups", ":".join((KEMS_OQS if variant == "ossl34" else ALL_KEMS)[k] for k in ALL_KEMS),
                 "--timeout", str(args.timeout)]
                + prov + mtls + vflags,
                stderr=log, env=env))
        time.sleep(0.3)
        combos = [(kem, k, cert) for kem in kems for k, cert in enumerate(CERTS)]
        done = {c: 0 for c in combos}
        rng = random.Random(seed)
        while any(done[c] < n for c in combos):
            order = [c for c in combos if done[c] < n]
            rng.shuffle(order)
            for c in order:
                kem, k, cert = c
                b = min(BATCH, n - done[c])
                d = os.path.join(certs, cert)
                client_auth = ["--cert", f"{d}/client.crt", "--key", f"{d}/client.key"] if args.mtls else []
                out = subprocess.run(
                    ["ip", "netns", "exec", f"{tag}-cli", bench, "client", "--host", "10.9.0.2",
                     "--port", str(PORT0 + k), "--ca", f"{d}/ca.crt", "--groups", kems[kem],
                     "--n", str(b), "--timeout", str(args.timeout), "--label", f"{kem}|{cert}"]
                    + client_auth + prov + vflags,
                    capture_output=True, text=True, check=True, env=env)
                got = 0
                for r in csv.DictReader(io.StringIO(out.stdout)):
                    r.update(profile=prof, loss_pct=loss, kem=kem, cert=cert, provider=args.provider,
                             mtls=int(args.mtls), i=done[c], run=phase, seed=seed, variant=variant,
                             backend=backend,
                             started_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
                    done[c] += 1
                    got += 1
                    rows.append(r)
                if got == 0:
                    raise RuntimeError(f"hs_bench returned no rows for {prof} {kem} {cert}: {out.stderr[-300:]}")
        for kem, k, cert in combos:
            rs = [r for r in rows if r["kem"] == kem and r["cert"] == cert]
            print(f"[{phase} {variant} {prof} loss={loss}%] {kem:15s} {cert:11s} "
                  f"ok {sum(int(r['ok']) for r in rs)}/{len(rs)}", flush=True)
    finally:
        for s in servers:
            s.terminate()
        emu.terminate()
        emu.wait(timeout=10)
        for s in servers:
            s.wait(timeout=5)
        sh(ns, "down", tag)
    flows = {}
    if os.path.exists(flows_csv):
        for f in csv.DictReader(open(flows_csv)):
            flows[f["local_port"]] = f
    for r in rows:
        f = flows.get(r["local_port"], {})
        for side in ("c2s", "s2c"):
            for what in ("pkts", "bytes", "lost"):
                r[f"wire_{side}_{what}"] = f.get(f"{side}_{what}", "")
        r["wire_qdrop"] = (int(f["c2s_qdrop"]) + int(f["s2c_qdrop"])) if f else ""
    return rows


def parse_overrides(s):
    out = {}
    for item in filter(None, (s or "").split(",")):
        k, v = item.split("=")
        out[k] = int(v)
    return out


def write_meta(out_dir):
    def cmd(argv):
        try:
            return subprocess.run(argv, capture_output=True, text=True).stdout.strip()
        except OSError:
            return ""

    def cpu_model():
        try:
            with open("/proc/cpuinfo") as fh:
                for line in fh:
                    if line.startswith("model name"):
                        return line.split(":", 1)[1].strip()
        except OSError:
            pass
        return ""
    meta = {"tool": "handshake/run_bench.py", "host": platform.node(), "kernel": platform.release(),
            "machine": platform.machine(), "cpu_model": cpu_model(),
            "cpus": os.cpu_count(), "openssl": cmd([f"{os.environ.get('PQC_PREFIX', '/opt/pqc')}/bin/openssl", "version"]),
            "python": sys.version.split()[0], "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "argv": sys.argv[1:], "note": "CPU and heap figures come from this host, not from a Raspberry Pi."}
    with open(os.path.join(out_dir, "run_meta.jsonl"), "a") as fh:
        fh.write(json.dumps(meta) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profiles-file", default=os.path.join(ROOT, "profiles.json"))
    ap.add_argument("--profiles", default="all")
    ap.add_argument("--sweep", default="0,1,2,5,10", help="loss %% levels; '' to skip")
    ap.add_argument("--no-nominal", action="store_true")
    ap.add_argument("--n", type=int, default=30, help="handshakes per combination, nominal run")
    ap.add_argument("--n-sweep", type=int, default=20)
    ap.add_argument("--n-slow", type=int, default=15, help="nominal N for links < 200 kbit/s")
    ap.add_argument("--n-sweep-slow", type=int, default=8)
    ap.add_argument("--n-profile", default="", help="per-profile nominal N, e.g. radio_12k5=40")
    ap.add_argument("--n-sweep-profile", default="", help="per-profile sweep N, e.g. radio_12k5=30")
    ap.add_argument("--timeout", type=float, default=60.0, help="seconds per handshake attempt")
    ap.add_argument("--provider", default="default", choices=["default", "oqs"])
    ap.add_argument("--no-mtls", dest="mtls", action="store_false")
    ap.add_argument("--kems", default="all", help="comma list of " + ",".join(ALL_KEMS))
    ap.add_argument("--variants", default="", help="mitigation/backend variants (see above); "
                    "runs only those, at nominal loss")
    ap.add_argument("--split-kem", action="store_true", help="one cell per key exchange (more parallel cells)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=8, help="cells run in parallel")
    ap.add_argument("--certs", default=os.path.join(ROOT, "certs"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "handshake"))
    a = ap.parse_args()
    if os.geteuid() != 0:
        sys.exit("needs root (network namespaces, TUN): sudo -E ...")
    a.kem_map = dict(ALL_KEMS) if a.kems == "all" else {k: ALL_KEMS[k] for k in a.kems.split(",")}
    prof_data = json.load(open(a.profiles_file))["profiles"]
    profs = list(prof_data) if a.profiles == "all" else a.profiles.split(",")
    n_nom, n_sw = parse_overrides(a.n_profile), parse_overrides(a.n_sweep_profile)
    os.makedirs(a.out, exist_ok=True)
    write_meta(a.out)
    out_path = os.path.join(a.out, "raw.csv")

    cells = []
    for p in profs:
        slow = prof_data[p]["rtu_to_master"]["rate_kbit"] < SLOW_KBIT
        nom_loss = prof_data[p]["rtu_to_master"].get("loss_pct", 0.0)
        if a.variants:
            for v in a.variants.split(","):
                if v not in VARIANT_FLAGS:
                    sys.exit(f"unknown variant {v}")
                cells.append(("mitigation", p, nom_loss, n_nom.get(p, a.n_slow if slow else a.n), v))
            continue
        if not a.no_nominal:
            cells.append(("nominal", p, nom_loss, n_nom.get(p, a.n_slow if slow else a.n), "baseline"))
        for l in filter(None, a.sweep.split(",")):
            cells.append(("sweep", p, float(l), n_sw.get(p, a.n_sweep_slow if slow else a.n_sweep), "baseline"))
    if a.split_kem:   # one cell per key exchange: 4x more parallelism for the slow links
        cells = [c + ((k,),) for c in cells for k in a.kem_map]
    else:
        cells = [c + (None,) for c in cells]
    # longest cells first, so the parallel run finishes sooner
    cells.sort(key=lambda c: (prof_data[c[1]]["rtu_to_master"]["rate_kbit"], -c[2]))

    lock = threading.Lock()

    def job(idx, cell):
        phase, p, loss, n, variant, only = cell
        tag = f"h{os.getpid() % 1000}x{idx}"
        # seed depends only on the cell (not the variant), so variants of a cell see the same loss pattern
        seed = a.seed * 100000 + zlib.crc32(f"{phase}|{p}|{loss}".encode()) % 100000
        with open(os.path.join(a.out, f"log_{p}.txt"), "a") as log:
            rows = run_cell(a, phase, p, loss, n, tag, seed, log, variant, only)
        with lock:
            new = not os.path.exists(out_path)
            with open(out_path, "a", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
                if new:
                    w.writeheader()
                w.writerows(rows)

    with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        for f in [ex.submit(job, i, c) for i, c in enumerate(cells)]:
            f.result()
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
