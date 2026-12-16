#!/usr/bin/env python3
"""
make_figures.py - publication figures (PDF + PNG, 300 dpi) from the raw results.

  .venv/bin/python analysis/make_figures.py --results results --out results/figures

Reads results/handshake/raw.csv and results/scada/raw.jsonl. Every figure also
gets a CSV with exactly the numbers it plots (figures/data/), so each figure
has a table view and can be redrawn in any tool.

Encoding used throughout: colour = certificate (ECDSA P-256, ML-DSA-44,
ML-DSA-65); line style / marker = key exchange. Colours are the first three
slots of a CVD-validated categorical palette (all pairs pass in light mode).
"""
import argparse
import csv
import json
import math
import os
import random
import statistics as st
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter  # noqa: E402


def plain_log(ax):
    """Log y axis with plain numbers (10, 100, 1,000; 0.2, 0.5 ...) instead of 10^n."""
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}" if v >= 1 else f"{v:g}"))
    ax.yaxis.set_minor_formatter(NullFormatter())

PROFILES = ["microwave_licensed", "private_lte", "lte_public", "lte450", "radio900_25k", "radio_12k5", "satellite_geo"]
PLABEL = {"microwave_licensed": "Licensed\nmicrowave", "private_lte": "Private\nLTE", "lte_public": "Public\nLTE",
          "lte450": "LTE 450", "radio900_25k": "900 MHz radio\n64 kbps", "radio_12k5": "12.5 kHz radio\n19.2 kbps",
          "satellite_geo": "GEO\nsatellite"}
PSHORT = {"microwave_licensed": "Microwave", "private_lte": "Private LTE", "lte_public": "Public LTE",
          "lte450": "LTE 450", "radio900_25k": "900 MHz 64 kbps", "radio_12k5": "12.5 kHz 19.2 kbps",
          "satellite_geo": "GEO satellite"}
# handshake runner names -> scada runner names
PTICK = {"microwave_licensed": "Micro-\nwave", "private_lte": "Private\nLTE", "lte_public": "Public\nLTE",
         "lte450": "LTE\n450", "radio900_25k": "900 MHz\n64 kbps", "radio_12k5": "12.5 kHz\n19.2 kbps",
         "satellite_geo": "GEO"}
KEMS = ["x25519", "p256", "x25519mlkem768", "mlkem768"]
KEM_SC = {"x25519": "ecdhe", "p256": "p256", "x25519mlkem768": "hybrid", "mlkem768": "mlkem768"}
KLABEL = {"x25519": "X25519", "p256": "P-256", "x25519mlkem768": "X25519MLKEM768", "mlkem768": "ML-KEM-768"}
CERTS = ["ecdsa-p256", "mldsa44", "mldsa65"]
CLABEL = {"ecdsa-p256": "ECDSA P-256", "mldsa44": "ML-DSA-44", "mldsa65": "ML-DSA-65"}
COLOR = {"ecdsa-p256": "#257de0", "mldsa44": "#f47230", "mldsa65": "#00b894"}
LSTYLE = {"x25519": "-", "p256": (0, (1, 1)), "x25519mlkem768": "--", "mlkem768": ":"}
MARKER = {"x25519": "o", "p256": "D", "x25519mlkem768": "s", "mlkem768": "^"}
# the five combinations used in every loss sweep
SWEEP = [("x25519", "ecdsa-p256"), ("x25519mlkem768", "ecdsa-p256"), ("x25519mlkem768", "mldsa44"),
         ("x25519mlkem768", "mldsa65"), ("mlkem768", "mldsa65")]
INK, INK2, GRID = "#191919", "#666666", "#e4e4e4"
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7, "axes.edgecolor": INK2,
    "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.4,
    "savefig.dpi": 300, "savefig.bbox": "tight", "pdf.fonttype": 42, "ps.fonttype": 42,
})
COL1, COL2 = 3.5, 7.16   # IEEE single / double column width, inches


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def boot_ci(a, b, reps=2000, seed=7):
    rng = random.Random(seed)
    rs = sorted(st.median(rng.choices(a, k=len(a))) / st.median(rng.choices(b, k=len(b))) for _ in range(reps))
    return pct(rs, 2.5), pct(rs, 97.5)


def save(fig, out, name, rows=None, header=None):
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(out, f"{name}.{ext}"))
    plt.close(fig)
    if rows:
        with open(os.path.join(out, "data", f"{name}.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
    print("wrote", name)


def load_hs(path):
    cells = defaultdict(list)
    meta = {}
    for r in csv.DictReader(open(path)):
        run = r["run"] if r["run"] != "mitigation" else f"mitigation:{r.get('variant') or 'baseline'}"
        key = (run, r["profile"], float(r["loss_pct"]), r["kem"], r["cert"])
        cells[key].append(r)
        if r["run"] == "nominal":
            meta[r["profile"]] = float(r["loss_pct"])
    return cells, meta


def first_resp(rs):
    return [float(r["handshake_ms"]) + float(r["app_rtt_ms"]) for r in rs if r["ok"] == "1"]


def legend_handles(kems, certs, marker=False):
    from matplotlib.lines import Line2D
    hs = [Line2D([], [], color=COLOR[c], lw=2.2, label=CLABEL[c]) for c in certs]
    hs += [Line2D([], [], color=INK2, ls=LSTYLE[k], marker=MARKER[k] if marker else None, ms=4, lw=1.2,
                  label=KLABEL[k]) for k in kems]
    return hs


# ---------------------------------------------------------------- handshake figures
def fig_time_by_link(cells, nominal, out):
    """Median time to first response per link, all 12 combinations, log scale."""
    fig, ax = plt.subplots(figsize=(COL2, 2.7))
    profs = [p for p in PROFILES if p in nominal]
    rows = []
    width = 0.8
    combos = [(k, c) for k in KEMS for c in CERTS]
    for i, p in enumerate(profs):
        for j, (k, c) in enumerate(combos):
            t = first_resp(cells.get(("nominal", p, nominal[p], k, c), []))
            if not t:
                continue
            x = i - width / 2 + width * (j + 0.5) / len(combos)
            m, lo, hi = st.median(t), pct(t, 25), pct(t, 75)
            ax.errorbar(x, m, yerr=[[m - lo], [hi - m]], fmt=MARKER[k], color=COLOR[c], ms=3.6, lw=0.8,
                        mec="white", mew=0.5, capsize=0)
            rows.append([p, nominal[p], k, c, len(t), round(m, 2), round(lo, 2), round(hi, 2)])
    plain_log(ax)
    ax.set_xticks(range(len(profs)), [PLABEL[p] for p in profs])
    ax.set_xlim(-0.6, len(profs) - 0.4)
    ax.set_ylabel("Time to first response (ms)\nmedian, bar = interquartile range")
    for i in range(1, len(profs)):
        ax.axvline(i - 0.5, color=GRID, lw=0.6)
    ax.grid(axis="x", visible=False)
    ax.legend(handles=legend_handles(KEMS, CERTS, marker=True), ncol=7, loc="upper center",
              bbox_to_anchor=(0.5, 1.16), frameon=False, handlelength=1.6, columnspacing=1.0)
    save(fig, out, "ttfr_by_link", rows,
         ["profile", "loss_pct", "kem", "cert", "n_ok", "median_ms", "p25_ms", "p75_ms"])


def fig_slowdown_heatmap(cells, nominal, out):
    profs = [p for p in PROFILES if p in nominal]
    combos = [(k, c) for k in KEMS for c in CERTS if (k, c) != ("x25519", "ecdsa-p256")]
    fig, ax = plt.subplots(figsize=(COL2, 3.3))
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    vmax = math.log(8)
    rows = []
    for i, (k, c) in enumerate(combos):
        for j, p in enumerate(profs):
            a = first_resp(cells.get(("nominal", p, nominal[p], k, c), []))
            b = first_resp(cells.get(("nominal", p, nominal[p], "x25519", "ecdsa-p256"), []))
            if len(a) < 3 or len(b) < 3:
                continue
            r = st.median(a) / st.median(b)
            lo, hi = boot_ci(a, b)
            ns = lo <= 1.0 <= hi
            rows.append([p, k, c, round(r, 4), round(lo, 4), round(hi, 4), int(not ns), len(a), len(b)])
            if ns:
                ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, color="#efefef", ec="white", lw=1.5))
                ax.text(j, i, "n.s.", ha="center", va="center", color=INK2, fontsize=6.5)
            else:
                v = min(max(math.log(max(r, 1.0)), 0), vmax) / vmax
                col = cmap(v)
                ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, color=col, ec="white", lw=1.5))
                ax.text(j, i, f"{r:.2f}" if r < 10 else f"{r:.1f}", ha="center", va="center", fontsize=6.5,
                        color="white" if v > 0.45 else INK)
    ax.set_xlim(-0.5, len(profs) - 0.5)
    ax.set_ylim(len(combos) - 0.5, -0.5)
    ax.set_xticks(range(len(profs)), [PLABEL[p] for p in profs])
    ax.set_yticks(range(len(combos)), [f"{KLABEL[k]} + {CLABEL[c]}" for k, c in combos])
    ax.tick_params(length=0)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("Slowdown of time to first response vs X25519 + ECDSA P-256 (ratio of medians, nominal loss). "
                 "n.s. = 95 % CI includes 1", loc="left", fontsize=7.5, color=INK2)
    save(fig, out, "ttfr_ratio_heatmap", rows,
         ["profile", "kem", "cert", "ratio", "ci95_lo", "ci95_hi", "significant", "n", "n_base"])


def fig_ecdf_radio(cells, nominal, out, prof="radio_12k5"):
    if prof not in nominal:
        return
    fig, ax = plt.subplots(figsize=(COL1, 2.5))
    rows = []
    for k in ["x25519", "x25519mlkem768", "mlkem768"]:
        for c in CERTS:
            rs = cells.get(("nominal", prof, nominal[prof], k, c), [])
            if not rs:
                continue
            t = sorted(x / 1000 for x in first_resp(rs))
            n = len(rs)
            ys = [(i + 1) / n for i in range(len(t))]
            ax.step([0] + t, [0] + ys, where="post", color=COLOR[c], ls=LSTYLE[k], lw=1.3)
            rows += [[prof, k, c, n, round(x, 4), round(y, 4)] for x, y in zip(t, ys)]
    ax.axvline(10, color=INK, lw=0.8, ls=(0, (4, 2)))
    ax.text(10.15, 1.0, "10 s", color=INK, fontsize=7, va="bottom")
    ax.set_xlabel("Time to first response (s)")
    ax.set_ylabel("Share of handshakes")
    ax.set_ylim(0, 1.02)
    ax.set_xlim(0, None)
    ax.set_title(f"{PSHORT[prof]}, nominal loss {nominal[prof]:g} %", loc="left", color=INK2)
    ax.legend(handles=legend_handles(["x25519", "x25519mlkem768", "mlkem768"], CERTS), loc="center left",
              bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=6.3, handlelength=2.2)
    save(fig, out, f"ecdf_{prof}", rows, ["profile", "kem", "cert", "n", "seconds", "share_le"])


def sweep_axes(used):
    cols = 4
    fig, axs = plt.subplots(2, cols, figsize=(COL2, 3.9), sharex=True)
    axs = axs.ravel()
    for a in axs[used:]:
        a.set_visible(False)
    return fig, axs


def fig_loss_completion(cells, out):
    """Share of handshakes whose first response arrived within 10 s, versus loss."""
    profs = [p for p in PROFILES if any(key[0] == "sweep" and key[1] == p for key in cells)]
    if not profs:
        return
    losses = sorted({key[2] for key in cells if key[0] == "sweep"})
    fig, axs = sweep_axes(len(profs))
    rows = []
    for ax, p in zip(axs, profs):
        for k, c in SWEEP:
            ys = []
            for l in losses:
                rs = cells.get(("sweep", p, l, k, c), [])
                t = first_resp(rs)
                share = sum(1 for x in t if x <= 10000) / len(rs) if rs else float("nan")
                done = len(t) / len(rs) if rs else float("nan")
                ys.append(share * 100)
                if rs:
                    rows.append([p, l, k, c, len(rs), round(share, 4), round(done, 4)])
            ax.plot(losses, ys, color=COLOR[c], ls=LSTYLE[k], marker=MARKER[k], ms=3, mec="white", mew=0.4)
        ax.set_ylim(-4, 104)
        ax.set_title(PSHORT[p], loc="left")
        ax.set_xticks(losses)
    for ax in axs[3:len(profs)]:
        ax.set_xlabel("Packet loss (%)")
        ax.xaxis.set_tick_params(labelbottom=True)
    axs[0].set_ylabel("Answered within 10 s (%)")
    axs[4].set_ylabel("Answered within 10 s (%)")
    if len(profs) < len(axs):
        axs[-1].set_visible(True)
        axs[-1].axis("off")
        axs[-1].legend(handles=legend_handles(["x25519", "x25519mlkem768", "mlkem768"], CERTS, marker=True),
                       loc="center", frameon=False)
    fig.tight_layout(h_pad=0.8, w_pad=0.6)
    save(fig, out, "loss_completion", rows,
         ["profile", "loss_pct", "kem", "cert", "n", "share_within_10s", "share_completed_60s"])


# sizes on the wire that the TLS 1.3 handshake must carry (bytes)
KEYSHARE = {"x25519": (32, 32), "p256": (65, 65), "x25519mlkem768": (1216, 1120), "mlkem768": (1184, 1088)}
SIGLEN = {"ecdsa-p256": 71, "mldsa44": 2420, "mldsa65": 3309}   # CertificateVerify signature (ECDSA DER ~70-72)


def der_len(path):
    import base64
    try:
        b64 = "".join(l for l in open(path).read().splitlines() if l and not l.startswith("-----"))
        return len(base64.b64decode(b64))
    except OSError:
        return None


def fig_bytes_breakdown(cells, nominal, out, certs_dir):
    """TLS handshake bytes (both directions) split into key shares, certificates, CertificateVerify, other.
    Key share and signature sizes are fixed by the algorithms, certificate sizes are read from the
    certificates used; 'other' is the measured total minus those (record headers, extensions, Finished...)."""
    ref = next((p for p in ["microwave_licensed", "private_lte"] if p in nominal), None)
    if not ref:
        return
    combos = [(k, c) for k in KEMS for c in CERTS]
    parts = [("Key shares", "#257de0"), ("Certificates", "#f47230"), ("CertificateVerify", "#00b894"),
             ("Other handshake records", "#bdbdbd")]
    fig, ax = plt.subplots(figsize=(COL1 + 0.4, 3.2))
    rows = []
    for y, (k, c) in enumerate(combos):
        rs = [r for r in cells.get(("nominal", ref, nominal[ref], k, c), []) if r["ok"] == "1"]
        if not rs:
            continue
        total = st.median(int(r["cli_hs_out"]) + int(r["cli_hs_in"]) for r in rs)
        leaves = [der_len(os.path.join(certs_dir, c, f"{role}.crt")) for role in ("server", "client")]
        if None in leaves:
            continue
        ks, cert, cv = sum(KEYSHARE[k]), sum(leaves), 2 * SIGLEN[c]
        other = total - ks - cert - cv
        left = 0
        for (name, col), v in zip(parts, [ks, cert, cv, other]):
            ax.barh(y, v / 1024, left=left / 1024, color=col, height=0.7, ec="white", lw=0.8)
            left += v
        ax.text(total / 1024 + 0.3, y, f"{total / 1024:.1f}", va="center", fontsize=6.3, color=INK)
        rows.append([ref, k, c, len(rs), int(total), ks, cert, cv, int(other)])
    ax.set_yticks(range(len(combos)), [f"{KLABEL[k]} + {CLABEL[c]}" for k, c in combos], fontsize=6.5)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("TLS handshake bytes, both directions (KiB)")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=col, label=n) for n, col in parts], ncol=2, loc="upper center",
              bbox_to_anchor=(0.35, 1.17), frameon=False, fontsize=6.3)
    save(fig, out, "bytes_breakdown", rows,
         ["profile", "kem", "cert", "n_ok", "tls_bytes_total", "key_shares", "certificates", "certificate_verify",
          "other"])


VARIANTS = [("baseline", "Baseline"), ("resume", "PSK resumption"), ("fullchain", "Full chain (root sent)"),
            ("nagle", "Nagle on"), ("initcwnd20", "Initial window 20"), ("ossl34", "OpenSSL 3.4 + oqs-provider")]
VCOLOR = {"resume": "#257de0", "fullchain": "#f47230", "nagle": "#00b894", "initcwnd20": "#f2a600", "ossl34": "#6a4ce2"}


def fig_mitigations(cells, out):
    """Median time to first response per variant relative to the baseline cell run alongside it."""
    present = {key[0].split(":")[1] for key in cells if key[0].startswith("mitigation:")}
    if "baseline" not in present:
        return
    variants = [(v, l) for v, l in VARIANTS if v in present and v != "baseline"]
    profs = [p for p in PROFILES if ("mitigation:baseline", p) in {(key[0], key[1]) for key in cells}]
    combos = [("x25519mlkem768", "mldsa44"), ("x25519mlkem768", "mldsa65"), ("x25519", "ecdsa-p256")]
    fig, axs = plt.subplots(len(combos), 1, figsize=(COL2, 5.6), sharex=True)
    rows = []
    for ax, (k, c) in zip(axs, combos):
        w = 0.8 / max(len(variants), 1)
        for i, p in enumerate(profs):
            bkey = next((key for key in cells if key[0] == "mitigation:baseline" and key[1] == p
                         and key[3] == k and key[4] == c), None)
            b = first_resp(cells.get(bkey, [])) if bkey else []
            for j, (v, lbl) in enumerate(variants):
                vkey = (f"mitigation:{v}",) + bkey[1:] if bkey else None
                t = first_resp(cells.get(vkey, [])) if vkey else []
                if len(t) < 3 or len(b) < 3:
                    continue
                r = st.median(t) / st.median(b)
                lo, hi = boot_ci(t, b)
                x = i - 0.4 + w * (j + 0.5)
                ax.bar(x, r - 1, bottom=1, width=w * 0.85, color=VCOLOR[v])
                ax.plot([x, x], [lo, hi], color=INK, lw=0.6)
                rows.append([p, k, c, v, len(t), len(b), round(r, 4), round(lo, 4), round(hi, 4)])
        ax.axhline(1, color=INK, lw=0.8)
        plain_log(ax)
        from matplotlib.ticker import FixedLocator
        ax.yaxis.set_major_locator(FixedLocator([0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.2, 1.5, 2, 3, 5]))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.set_xticks(range(len(profs)), [PLABEL[p] for p in profs])
        ax.set_title(f"{KLABEL[k]} + {CLABEL[c]}", loc="left", fontsize=7.5)
        ax.grid(axis="x", visible=False)
        ax.set_ylabel("Relative to\nbaseline (log)")
        for i in range(1, len(profs)):
            ax.axvline(i - 0.5, color=GRID, lw=0.6)
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(color=VCOLOR[v], label=l) for v, l in variants], ncol=len(variants),
               loc="upper center", bbox_to_anchor=(0.5, 1.03), frameon=False)
    fig.tight_layout(h_pad=0.6)
    save(fig, out, "mitigations", rows,
         ["profile", "kem", "cert", "variant", "n", "n_base", "ratio", "ci95_lo", "ci95_hi"])


def fig_hs_sweep(cells, out):
    profs = [p for p in PROFILES if any(key[0] == "sweep" and key[1] == p for key in cells)]
    if not profs:
        return
    losses = sorted({key[2] for key in cells if key[0] == "sweep"})
    fig, axs = sweep_axes(len(profs))
    rows = []
    for ax, p in zip(axs, profs):
        for k, c in SWEEP:
            ms, p90 = [], []
            for l in losses:
                rs = cells.get(("sweep", p, l, k, c), [])
                t = first_resp(rs)
                ms.append(st.median(t) / 1000 if t else float("nan"))
                p90.append(pct(t, 90) / 1000 if t else float("nan"))
                if rs:
                    rows.append([p, l, k, c, len(rs), len(t), round(ms[-1], 4), round(p90[-1], 4),
                                 round(sum(1 for x in t if x <= 10000) / len(rs), 4)])
            ax.plot(losses, ms, color=COLOR[c], ls=LSTYLE[k], marker=MARKER[k], ms=3, mec="white", mew=0.4)
        plain_log(ax)
        ax.set_title(PSHORT[p], loc="left", color=INK)
        ax.set_xticks(losses)
    for ax in axs[3:len(profs)]:
        ax.set_xlabel("Packet loss (%)")
        ax.xaxis.set_tick_params(labelbottom=True)
    axs[0].set_ylabel("Median time to\nfirst response (s)")
    axs[4].set_ylabel("Median time to\nfirst response (s)")
    lax = axs[-1] if len(profs) < len(axs) else axs[0]
    lax.set_visible(True)
    if len(profs) < len(axs):
        lax.axis("off")
        lax.legend(handles=legend_handles(["x25519", "x25519mlkem768", "mlkem768"], CERTS, marker=True),
                   loc="center", frameon=False)
    fig.tight_layout(h_pad=0.8, w_pad=0.6)
    save(fig, out, "loss_ttfr", rows,
         ["profile", "loss_pct", "kem", "cert", "n", "n_ok", "median_s", "p90_s", "share_within_10s"])


def fig_bytes_cpu(cells, nominal, out):
    ref = next((p for p in ["microwave_licensed", "private_lte"] if p in nominal), None)
    if not ref:
        return
    combos = [(k, c) for k in KEMS for c in CERTS]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(COL2, 2.9), sharey=True)
    rows = []
    ys = list(range(len(combos)))
    for y, (k, c) in zip(ys, combos):
        rs = [r for r in cells.get(("nominal", ref, nominal[ref], k, c), []) if r["ok"] == "1"]
        if not rs:
            continue
        c2s = st.median(int(r["wire_c2s_bytes"]) for r in rs if r["wire_c2s_bytes"]) / 1024
        s2c = st.median(int(r["wire_s2c_bytes"]) for r in rs if r["wire_s2c_bytes"]) / 1024
        ccpu = st.median(float(r["cli_cpu_us"]) for r in rs) / 1000
        scpu = st.median(float(r["srv_cpu_us"]) for r in rs) / 1000
        a1.barh(y, s2c, color=COLOR[c], height=0.7)
        a1.barh(y, c2s, left=s2c, color=COLOR[c], alpha=0.45, height=0.7, ec="white", lw=1)
        a1.text(s2c + c2s + 0.3, y, f"{s2c + c2s:.1f}", va="center", fontsize=6.5, color=INK)
        a2.barh(y - 0.18, scpu, color=COLOR[c], height=0.34)
        a2.barh(y + 0.18, ccpu, color=COLOR[c], alpha=0.45, height=0.34)
        rows.append([ref, k, c, len(rs), round(s2c * 1024), round(c2s * 1024), round(scpu, 3), round(ccpu, 3)])
    a1.set_yticks(ys, [f"{KLABEL[k]} + {CLABEL[c]}" for k, c in combos])
    a1.invert_yaxis()
    a1.set_xlabel("IP bytes per handshake (KiB)\nsolid = RTU to master, light = master to RTU")
    a2.set_xlabel("CPU per handshake (ms), x86-64 cloud VM\nsolid = RTU (server), light = master (client)")
    a1.grid(axis="y", visible=False)
    a2.grid(axis="y", visible=False)
    a2.set_title("Not measured on a Raspberry Pi", loc="left", color=INK2, fontsize=7)
    fig.tight_layout(w_pad=1.0)
    save(fig, out, "bytes_direction_cpu_vm", rows,
         ["profile", "kem", "cert", "n_ok", "bytes_rtu_to_master", "bytes_master_to_rtu", "server_cpu_ms_vm",
          "client_cpu_ms_vm"])


# ---------------------------------------------------------------- SCADA figures
def load_sc(path):
    cells = defaultdict(list)
    for l in open(path):
        r = json.loads(l)
        cells[(r["run"], r["profile"], float(r["loss_pct"]), r["proto"], r["group"], r["sig"])].append(r)
    return cells


def first_data(rs):
    out = []
    for r in rs:
        if not r.get("ok"):
            continue
        fp = r.get("integrity_ms") if r["proto"] == "dnp3" else r.get("first_poll_ms")
        if r.get("handshake_ms") is not None and fp is not None:
            out.append(r["handshake_ms"] + fp)
    return out


def fig_scada_nominal(sc, out):
    nominal = {key[1]: key[2] for key in sc if key[0] == "nominal"}
    profs = [p for p in PROFILES if p in nominal]
    if not profs:
        return
    fig, axs = plt.subplots(1, 2, figsize=(COL2, 2.7), sharey=True)
    rows = []
    for ax, proto in zip(axs, ["dnp3", "modbus"]):
        for i, p in enumerate(profs):
            for j, (k, c) in enumerate(SWEEP):
                rs = sc.get(("nominal", p, nominal[p], proto, KEM_SC[k], c), [])
                t = first_data(rs)
                if not t:
                    continue
                x = i - 0.36 + 0.72 * (j + 0.5) / len(SWEEP)
                m, lo, hi = st.median(t), pct(t, 25), pct(t, 75)
                ax.errorbar(x, m, yerr=[[m - lo], [hi - m]], fmt=MARKER[k], color=COLOR[c], ms=3.6, lw=0.8,
                            mec="white", mew=0.5)
                rows.append([proto, p, nominal[p], k, c, len(rs), len(t), round(m, 2), round(lo, 2), round(hi, 2)])
        plain_log(ax)
        ax.set_xticks(range(len(profs)), [PTICK[p] for p in profs], fontsize=6.3)
        ax.set_title("DNP3/TLS (OpenDNP3)" if proto == "dnp3" else "Modbus/TLS (pymodbus)", loc="left")
        ax.grid(axis="x", visible=False)
    axs[0].set_ylabel("Handshake + first poll (ms)\nmedian, bar = IQR")
    axs[1].legend(handles=legend_handles(["x25519", "x25519mlkem768", "mlkem768"], CERTS, marker=True),
                  loc="upper left", frameon=False, fontsize=6.2)
    fig.tight_layout(w_pad=0.8)
    save(fig, out, "scada_handshake", rows,
         ["proto", "profile", "loss_pct", "kem", "cert", "n", "n_ok", "median_ms", "p25_ms", "p75_ms"])


def fig_scada_sweep(sc, out):
    profs = [p for p in PROFILES if any(key[0] == "sweep" and key[1] == p for key in sc)]
    if not profs:
        return
    losses = sorted({key[2] for key in sc if key[0] == "sweep"})
    rows = []
    for proto in ["dnp3", "modbus"]:
        fig, axs = sweep_axes(len(profs))
        for ax, p in zip(axs, profs):
            for k, c in SWEEP:
                ys = []
                for l in losses:
                    rs = sc.get(("sweep", p, l, proto, KEM_SC[k], c), [])
                    t = first_data(rs)
                    share = sum(1 for x in t if x <= 10000) / len(rs) if rs else float("nan")
                    ys.append(share * 100)
                    if rs:
                        rows.append([proto, p, l, k, c, len(rs), len(t), round(share, 4),
                                     round(st.median(t), 1) if t else ""])
                ax.plot(losses, ys, color=COLOR[c], ls=LSTYLE[k], marker=MARKER[k], ms=3, mec="white", mew=0.4)
            ax.set_ylim(-4, 104)
            ax.set_title(PSHORT[p], loc="left")
            ax.set_xticks(losses)
        for ax in axs[3:len(profs)]:
            ax.set_xlabel("Packet loss (%)")
            ax.xaxis.set_tick_params(labelbottom=True)
        axs[0].set_ylabel("First data within 10 s (%)")
        axs[4].set_ylabel("First data within 10 s (%)")
        if len(profs) < len(axs):
            axs[-1].set_visible(True)
            axs[-1].axis("off")
            axs[-1].legend(handles=legend_handles(["x25519", "x25519mlkem768", "mlkem768"], CERTS, marker=True),
                           loc="center", frameon=False, title=("DNP3/TLS" if proto == "dnp3" else "Modbus/TLS"))
        fig.tight_layout(h_pad=0.8, w_pad=0.6)
        save(fig, out, f"scada_loss_{proto}")
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    with open(os.path.join(out, "data", "scada_loss.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["proto", "profile", "loss_pct", "kem", "cert", "n", "n_ok", "share_first_data_within_10s",
                    "median_first_data_ms"])
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--out", default=None)
    ap.add_argument("--certs", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "certs"))
    a = ap.parse_args()
    out = a.out or os.path.join(a.results, "figures")
    os.makedirs(out, exist_ok=True)
    hs_path = os.path.join(a.results, "handshake", "raw.csv")
    if os.path.exists(hs_path):
        cells, nominal = load_hs(hs_path)
        fig_time_by_link(cells, nominal, out)
        fig_slowdown_heatmap(cells, nominal, out)
        fig_ecdf_radio(cells, nominal, out, "radio_12k5")
        fig_ecdf_radio(cells, nominal, out, "radio900_25k")
        fig_hs_sweep(cells, out)
        fig_loss_completion(cells, out)
        fig_bytes_cpu(cells, nominal, out)
        fig_bytes_breakdown(cells, nominal, out, a.certs)
        fig_mitigations(cells, out)
    sc_path = os.path.join(a.results, "scada", "raw.jsonl")
    if os.path.exists(sc_path):
        sc = load_sc(sc_path)
        fig_scada_nominal(sc, out)
        fig_scada_sweep(sc, out)


if __name__ == "__main__":
    main()
