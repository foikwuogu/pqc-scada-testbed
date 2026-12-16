#!/usr/bin/env python3
"""
run_scada.py - DNP3/TLS (OpenDNP3) and Modbus/TLS (pymodbus) over the emulated link profiles.

A *cell* is one (phase, profile, loss level, protocol). For every key-exchange x certificate
combination in a cell, a fresh link emulator, RTU/outstation and master are started; the master
opens N connections one after another, and on each runs a full mutual TLS 1.3 handshake, one
first poll (DNP3 integrity poll / Modbus read), more polls and one control (DNP3 CROB / Modbus write).
One JSON row per connection goes to <out>/raw.jsonl, with the emulator's wire counters for the
whole combination.

Phases: 'nominal' = every combination at each profile's nominal loss;
        'sweep'   = a subset of combinations (--sweep-combos) at the --sweep loss levels.
--dnp3-confirm-timeout-ms N runs DNP3 with the outstation's application confirm timeouts raised from
OpenDNP3's 5 s default to N ms; rows are labelled variant "dnp3_tuned" (default rows: "default").

  sudo -E .venv/bin/python scada/run_scada.py                                   # everything
  sudo -E .venv/bin/python scada/run_scada.py --profiles radio900_25k --sweep '' --protos dnp3

Topology per cell: netns <tag>-cli (master, 10.9.0.1) <== linkemu ==> netns <tag>-srv (RTU, 10.9.0.2).
Needs root. Run with the repository's virtualenv Python (pymodbus) after `source common/env.sh`.
"""
import argparse, concurrent.futures as cf, csv, json, os, platform, signal, subprocess, sys, tempfile, threading, time, zlib
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PY = os.environ.get("PQC_PY", str(ROOT / ".venv/bin/python"))
GROUPS = ["ecdhe", "p256", "hybrid", "mlkem768"]
SIGS = ["ecdsa-p256", "mldsa44", "mldsa65"]
SWEEP_COMBOS = "ecdhe/ecdsa-p256,hybrid/ecdsa-p256,hybrid/mldsa44,hybrid/mldsa65,mlkem768/mldsa65"
PORTS = {"modbus": 8802, "dnp3": 20001}
# (nominal N, sweep N, per-request timeout s). At least 30 connections per test case everywhere
# (design document); slow links get longer per-request timeouts.
PLAN = {"microwave_licensed": (30, 30, 60), "private_lte": (30, 30, 60), "lte_public": (30, 30, 60),
        "lte450": (30, 30, 60), "radio900_25k": (30, 30, 120), "radio_12k5": (30, 30, 180),
        "satellite_geo": (30, 30, 120)}
TIME = "/usr/bin/time"   # GNU time: CPU seconds and peak RSS of the master and the RTU per combination
lock = threading.Lock()
NS = ROOT / "common" / "netns_setup.sh"


def sh(*argv, check=True):
    """Run one command without a shell (arguments are passed as a list)."""
    subprocess.run([str(x) for x in argv], check=check)


def timed(cmd, out_file):
    return [TIME, "-f", "%U %S %M", "-o", out_file] + cmd if os.path.exists(TIME) else cmd


def read_time(path):
    """-> (cpu_s, max_rss_kb) from GNU time's output, or (None, None)."""
    try:
        u, s_, m = open(path).read().split()[-3:]
        return round(float(u) + float(s_), 3), int(m)
    except (OSError, ValueError):
        return None, None


def stop_timed(proc):
    """Stop the program under GNU time (not time itself), so time still writes its report."""
    try:
        kids = open(f"/proc/{proc.pid}/task/{proc.pid}/children").read().split()
    except OSError:
        kids = []
    for k in kids:
        try:
            os.kill(int(k), signal.SIGTERM)
        except ProcessLookupError:
            pass
    if not kids:
        proc.terminate()


def run_combo(a, prof, loss, proto, group, sig, n, timeout, tag, seed, log):
    tmp = tempfile.mkdtemp(prefix=f"sc-{tag}-")
    flows, ready = f"{tmp}/flows.csv", f"{tmp}/ready"
    sh(NS, "down", tag, check=False)
    sh(NS, "up", tag)
    emu = subprocess.Popen([sys.executable, str(ROOT / "common/linkemu.py"), "--cli-ns", f"{tag}-cli",
                            "--srv-ns", f"{tag}-srv", "--profile", a.profiles_file, "--name", prof,
                            "--loss", str(loss), "--seed", str(seed), "--server-ports", str(PORTS[proto]),
                            "--flows-out", flows, "--ready-file", ready], stderr=log)
    for _ in range(200):
        if os.path.exists(ready):
            break
        time.sleep(0.05)
    sh(NS, "tun", tag)
    common = ["--group", group, "--sig", sig]
    certs = str(a.certs)
    if proto == "modbus":
        srv = [PY, str(ROOT / "scada/modbus/rtu.py"), "--port", "8802", "--host", "10.9.0.2",
               "--certdir", f"{certs}/{sig}"] + common
        cli = [PY, str(ROOT / "scada/modbus/master.py"), "--host", "10.9.0.2", "--port", "8802",
               "--certdir", f"{certs}/{sig}", "--connects", str(n), "--polls", str(a.polls),
               "--timeout", str(timeout)] + common
    else:
        srv = [str(ROOT / "scada/dnp3/build/dnp3-outstation"), "--certdir", certs, "--bind", "10.9.0.2"] + common
        if a.dnp3_confirm_timeout_ms:
            srv += ["--confirm-timeout-ms", str(a.dnp3_confirm_timeout_ms)]
        cli = [str(ROOT / "scada/dnp3/build/dnp3-master"), "--certdir", certs, "--host", "10.9.0.2",
               "--connects", str(n), "--polls", str(a.polls), "--timeout-ms", str(timeout * 1000)] + common
    t_srv, t_cli = f"{tmp}/time_rtu.txt", f"{tmp}/time_master.txt"
    server = subprocess.Popen(["ip", "netns", "exec", f"{tag}-srv"] + timed(srv, t_srv), stdout=log, stderr=log)
    time.sleep(1.5 if proto == "modbus" else 0.5)
    rows = []
    t0 = time.time()
    try:
        out = subprocess.run(["ip", "netns", "exec", f"{tag}-cli"] + timed(cli, t_cli), capture_output=True, text=True,
                             timeout=n * timeout * (a.polls + 3) + 120)
        for line in out.stdout.splitlines():
            if line.startswith("{"):
                r = json.loads(line)
                if not r.get("summary"):
                    rows.append(r)
        if len(rows) < n:
            log.write(f"[{prof} {proto} {group} {sig}] master exited {out.returncode} with {len(rows)}/{n} rows: "
                      f"{out.stderr[-500:]}\n")
            for i in range(len(rows), n):
                rows.append({"proto": proto, "group": group, "sig": sig, "i": i, "ok": False,
                             "error": f"master exited ({out.returncode})"})
    except subprocess.TimeoutExpired:
        for i in range(len(rows), n):
            rows.append({"proto": proto, "group": group, "sig": sig, "i": i, "ok": False, "error": "runner timeout"})
    finally:
        wall = time.time() - t0
        stop_timed(server); emu.terminate()
        try:
            server.wait(10); emu.wait(10)
        except subprocess.TimeoutExpired:
            server.kill(); emu.kill()
        sh(NS, "down", tag)
    wire = {"c2s_bytes": 0, "s2c_bytes": 0, "c2s_pkts": 0, "s2c_pkts": 0, "c2s_lost": 0, "s2c_lost": 0, "flows": 0}
    if os.path.exists(flows):
        for f in csv.DictReader(open(flows)):
            wire["flows"] += 1
            for k in list(wire):
                if k in f:
                    wire[k] += int(f[k])
    cpu_m, rss_m = read_time(t_cli)
    cpu_r, rss_r = read_time(t_srv)
    for r in rows:
        r.update(combo_master_cpu_s=cpu_m, combo_master_maxrss_kb=rss_m, combo_rtu_cpu_s=cpu_r, combo_rtu_maxrss_kb=rss_r)
        if not r.get("ok") and not r.get("error"):
            r["error"] = "poll or control failed"
        r.update(variant="dnp3_tuned" if (proto == "dnp3" and a.dnp3_confirm_timeout_ms) else "default",
                 profile=prof, loss_pct=loss, n=n, polls=a.polls, timeout_s=timeout, wall_s=round(wall, 2),
                 seed=seed, **{f"wire_{k}": v for k, v in wire.items()})
    return rows


def run_cell(a, idx, phase, prof, loss, proto, combo, n, timeout):
    """One cell = one (phase, profile, loss, protocol, group/sig) test case, with its own namespaces."""
    tag = f"s{os.getpid() % 1000}x{idx}"
    # same seed for every combination of a (phase, profile, loss, protocol): they see the same loss pattern
    seed = a.seed * 100000 + zlib.crc32(f"{phase}|{prof}|{loss}|{proto}".encode()) % 100000
    with open(a.out / f"log_{prof}.txt", "a") as log:
        for g, s in [combo]:
            rows = run_combo(a, prof, loss, proto, g, s, n, timeout, tag, seed, log)
            for r in rows:
                r["run"] = phase
            with lock:
                with open(a.out / "raw.jsonl", "a") as fh:
                    for r in rows:
                        fh.write(json.dumps(r) + "\n")
            ok = sum(1 for r in rows if r.get("ok"))
            print(f"[{phase} {prof} loss={loss}%] {proto:6} {g:9} {s:10} ok {ok}/{len(rows)}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profiles-file", default=str(ROOT / "profiles.json"))
    ap.add_argument("--profiles", default="all")
    ap.add_argument("--protos", default="dnp3,modbus")
    ap.add_argument("--groups", default=",".join(GROUPS))
    ap.add_argument("--sigs", default=",".join(SIGS))
    ap.add_argument("--sweep", default="0,1,2,5,10", help="loss %% levels; '' to skip the sweep")
    ap.add_argument("--sweep-combos", default=SWEEP_COMBOS, help="group/sig pairs used in the sweep")
    ap.add_argument("--no-nominal", action="store_true")
    ap.add_argument("--polls", type=int, default=5)
    ap.add_argument("--connects", type=int, default=0, help="override connections per combination")
    ap.add_argument("--jobs", type=int, default=8, help="cells run in parallel")
    ap.add_argument("--dnp3-confirm-timeout-ms", type=int, default=0,
                    help="raise the DNP3 outstation's confirm timeouts (variant dnp3_tuned)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--certs", default=str(ROOT / "certs"))
    ap.add_argument("--out", default=str(ROOT / "results" / "scada"))
    a = ap.parse_args()
    if os.geteuid() != 0:
        sys.exit("needs root (network namespaces): sudo -E ...")
    a.out = pathlib.Path(a.out); a.out.mkdir(parents=True, exist_ok=True)
    prof_data = json.load(open(a.profiles_file))["profiles"]
    profs = list(prof_data) if a.profiles == "all" else a.profiles.split(",")
    full = [(g, s) for g in a.groups.split(",") for s in a.sigs.split(",")]
    sweep_combos = [tuple(c.split("/")) for c in a.sweep_combos.split(",")]
    with open(a.out / "run_meta.jsonl", "a") as fh:
        fh.write(json.dumps({"tool": "scada/run_scada.py", "host": platform.node(), "kernel": platform.release(),
                             "cpus": os.cpu_count(), "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                             "argv": sys.argv[1:]}) + "\n")
    cells = []
    for p in profs:
        n_nom, n_sw, to = PLAN.get(p, (10, 10, 120))
        if a.connects:
            n_nom = n_sw = a.connects
        for proto in a.protos.split(","):
            if not a.no_nominal:
                for c in full:
                    cells.append(("nominal", p, prof_data[p]["rtu_to_master"].get("loss_pct", 0.0), proto, c, n_nom, to))
            for l in filter(None, a.sweep.split(",")):
                for c in sweep_combos:
                    cells.append(("sweep", p, float(l), proto, c, n_sw, to))
    # slowest links and highest loss first (longest cells), the rest in a seeded random order
    rng = __import__("random").Random(a.seed)
    rng.shuffle(cells)
    cells.sort(key=lambda c: (prof_data[c[1]]["rtu_to_master"]["rate_kbit"], -c[2]))
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for f in [ex.submit(run_cell, a, i, *c) for i, c in enumerate(cells)]:
            f.result()
    print(f"wrote {a.out / 'raw.jsonl'}")


if __name__ == "__main__":
    main()
