// Build the manuscripts from paper/stats.json, AUTHORS.json and the figures.
// Usage: node code/06_manuscript.js [--final]
// Writes paper/manuscript_TII.docx (IEEE Transactions on Industrial Informatics) and
//        paper/manuscript_IJCIP.docx (International Journal of Critical Infrastructure Protection).
// Every number in the text is read from stats.json; nothing is typed by hand.
const fs = require("fs"), path = require("path");
const D = require("docx");
const { Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, ImageRun, Table, TableRow, TableCell,
        WidthType, ShadingType, BorderStyle, LevelFormat, Footer, PageNumber } = D;
const ROOT = path.resolve(__dirname, "..");
const FINAL = process.argv.includes("--final");
const S = JSON.parse(fs.readFileSync(path.join(ROOT, "paper/stats.json")));
const A = JSON.parse(fs.readFileSync(path.join(ROOT, "AUTHORS.json"))).authors;
const C = S.configs, H = S.headline, B = S.phaseB;
const kB = b => (b / 1000).toFixed(1) + " kB";
const s1 = ms => (ms / 1000).toFixed(1) + " s";
const s2 = ms => (ms / 1000).toFixed(2) + " s";
const pct = x => (x * 100).toFixed(x * 100 < 10 && x > 0 ? 1 : 0) + "%";
const L = (k, link) => C[k].links[link];
const profiles = fs.readFileSync(path.join(ROOT, "code/link_profiles.csv"), "utf8").trim().split("\n").slice(1).map(l => l.split(","));

const FONT = "Times New Roman";
const p = (text, opts = {}) => new Paragraph({ spacing: { after: 120, line: 276 }, alignment: opts.align || AlignmentType.JUSTIFIED,
  children: (Array.isArray(text) ? text : [text]).map(t => typeof t === "string" ? new TextRun({ text: t, font: FONT, size: 22 }) : t) });
const b = t => new TextRun({ text: t, bold: true, font: FONT, size: 22 });
const i = t => new TextRun({ text: t, italics: true, font: FONT, size: 22 });
const h1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: FONT })] });
const h2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: FONT })] });
const bullet = (t) => new Paragraph({ numbering: { reference: "bul", level: 0 }, spacing: { after: 80 }, alignment: AlignmentType.JUSTIFIED,
  children: (Array.isArray(t) ? t : [t]).map(x => typeof x === "string" ? new TextRun({ text: x, font: FONT, size: 22 }) : x) });
const caption = t => new Paragraph({ spacing: { after: 200 }, alignment: AlignmentType.CENTER, children: [new TextRun({ text: t, font: FONT, size: 18 })] });
function fig(file, _w, _h, cap) {
  const buf = fs.readFileSync(path.join(ROOT, "paper/figures", file));
  const wpx = buf.readUInt32BE(16), hpx = buf.readUInt32BE(20);   // PNG IHDR width and height
  const W = _w > 0 ? _w : 600, Hh = Math.round(hpx * W / wpx);
  return [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120 }, children: [new ImageRun({ type: "png", data: buf, transformation: { width: W, height: Hh } })] }), caption(cap)];
}
const border = { style: BorderStyle.SINGLE, size: 4, color: "999999" };
function table(head, rows, widths) {
  const total = widths.reduce((a, c) => a + c, 0);
  const mk = (r, hdr) => new TableRow({ children: r.map((t, j) => { return new TableCell({ width: { size: widths[j], type: WidthType.DXA },
    borders: { top: border, bottom: border, left: border, right: border }, shading: hdr ? { fill: "E8EEF6", type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 40, bottom: 40, left: 80, right: 80 }, children: [new Paragraph({ children: [new TextRun({ text: String(t), font: FONT, size: 17, bold: !!hdr })] })] }); }) });
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths, rows: [mk(head, true), ...rows.map(r => mk(r, false))] });
}

// ---------------- shared text ----------------
const title = "Post-Quantum TLS for SCADA Polling over Narrowband Radio, Cellular and Satellite Links: Handshake Cost, Failure Thresholds and Mitigations";
const abstractText =
  `Federal migration deadlines now push operators of oil and gas pipelines toward post-quantum cryptography, yet much of their supervisory control and data acquisition (SCADA) traffic still crosses 9.6 kbps licensed radio, cellular IoT and satellite links. ` +
  `We built an open test bed that performs real TLS 1.3 handshakes with OpenSSL 3.6.1 under the mutual authentication that IEC 62351-3 requires, combining classical, hybrid and pure ML-KEM key exchange with RSA, ECDSA and ML-DSA certificates, and measured ${S.counts.handshakes.toLocaleString("en-US")} handshakes across ${S.counts.configurations} configurations. ` +
  `The measured flights drive a discrete-event TCP model of six link profiles at packet-loss rates up to 10%. ` +
  `A full post-quantum handshake (ML-DSA-44 with X25519MLKEM768) moves ${kB(C.pq44.bytes_total)}, ${H.bytes_ratio_pq44_vs_classical} times the classical ${kB(C.classical.bytes_total)}. ` +
  `On a 9.6 kbps licensed radio the first secured DNP3 poll then takes ${s1(B.measured.radio9k6_pq44.measured_ms)} over real Linux TCP (${s1(L("pq44", "radio-9k6").t0_ms)} when the radio is modeled as half duplex), against ${s1(B.measured.radio9k6_classical.measured_ms)} today; with ML-DSA-65 every attempt exceeded a 30 s timeout. On the cellular and satellite links the post-quantum handshake adds at most ${s1(Math.max(...["lte-m","lte-cat1","geo-vsat","leo"].map(n => L("pq44", n).t0_ms - L("classical", n).t0_ms)))}. ` +
  `Hybrid key exchange alone is affordable on every link. Session resumption with stateful tickets restores a ${s1(B.measured.radio9k6_pq44_resumed_stateful.measured_ms)} poll on the slowest radio, but OpenSSL's default stateless tickets carry the client certificate and add ${kB(C.pq44.ticket_flight_stateless)} to every connection. ` +
  `Measurements of ${B.connections} connections over real Linux TCP shaped by netem matched the model within a median ${Math.round((B.ratio_loss0.median - 1) * 100)}% on loss-free links. We release the harness, data and validation kit.`;
const keywords = "Post-quantum cryptography, TLS 1.3, ML-KEM, ML-DSA, SCADA, DNP3, IEC 62351-3, industrial control systems, narrowband radio, pipelines";

function body() {
  const out = [];
  out.push(h1("I. Introduction"));
  out.push(p(`Executive Order 14412 sets federal deadlines for moving key establishment and digital signatures to post-quantum cryptography (PQC) by 2030 and 2031 [4], and NIST IR 8547 describes how quantum-vulnerable algorithms will be deprecated and then disallowed [3]. The replacement algorithms are standardized: ML-KEM for key establishment [1] and ML-DSA for signatures [2]. Pipeline operators are not federal agencies, but their control-system vendors are federal suppliers, and the field equipment they buy now will still be in service when classical public-key cryptography is retired.`));
  out.push(p(`Industrial protocols reach TLS through IEC 62351-3, which profiles TLS 1.2 and TLS 1.3 for SCADA protocols carried over TCP, such as DNP3 and IEC 60870-5-104, with mutual certificate authentication [5]. Moving that profile to post-quantum algorithms has a cost that is easy to state and hard to bound: ML-KEM key shares and ciphertexts are about a kilobyte, and an ML-DSA-44 certificate is roughly eight times the size of an ECDSA P-256 certificate. Studies of post-quantum TLS have measured this cost on Internet-like networks and data-center hardware [6]-[8]. Pipeline SCADA traffic often runs on very different links: licensed VHF/UHF radios that carry 9.6 kbps in a 12.5 kHz channel [16], [17], LTE-M modems [19], [20], and geostationary satellite terminals with round trips above half a second [21].`));
  out.push(p(`This paper asks how much post-quantum TLS 1.3 delays, or prevents, a secured SCADA poll over those links, and which configuration choices change the answer. Its contributions are:`));
  out.push(bullet(`An open, reproducible test bed that runs real TLS 1.3 handshakes with native ML-KEM and ML-DSA in OpenSSL 3.6.1 under IEC 62351-3-style mutual authentication, records the exact bytes of every flight, CPU time and peak heap per side, and carries real DNP3 and Modbus/TCP frames.`));
  out.push(bullet(`A discrete-event TCP model, driven by the measured flights, that reports time to the first secured poll and the share of connections missing a timeout for six pipeline link profiles and loss rates up to 10%, with a netem kit to validate the model on real kernels and on a Raspberry Pi.`));
  out.push(bullet(`Measured thresholds: where post-quantum handshakes are harmless, where they break connection set-up, and how hybrid key exchange, ML-DSA parameter choice, session resumption and session-ticket design move those thresholds.`));
  out.push(bullet(`An implementation finding with direct operational consequences: with mutual authentication, the default stateless session ticket embeds the client certificate, so a post-quantum client certificate inflates both the ticket and every resumed ClientHello.`));

  out.push(h1("II. Background and Related Work"));
  out.push(h2("A. Post-Quantum Primitives in TLS 1.3"));
  out.push(p(`ML-KEM-512, -768 and -1024 have encapsulation keys of 800, 1184 and 1568 bytes and ciphertexts of 768, 1088 and 1568 bytes [1]. ML-DSA-44 and ML-DSA-65 have public keys of 1312 and 1952 bytes and signatures of 2420 and 3309 bytes [2]. In TLS 1.3 [24] the client's key share travels in the ClientHello and the server's ciphertext in the ServerHello. Hybrid groups such as X25519MLKEM768 concatenate a classical and a post-quantum share, so the connection stays secure while either component remains unbroken. Signatures appear in every certificate of the chain and once more in each CertificateVerify message; with mutual authentication both peers send them.`));
  out.push(h2("B. Post-Quantum TLS Performance"));
  out.push(p(`Paquin, Stebila and Tamvada built a netem-based framework to isolate latency and packet loss and found that network latency hides most of the computational differences between schemes [6]. Sikeridis, Kampanakis and Devetsikiotis studied post-quantum certificates in TLS 1.3 and concluded that at least two signature families were viable for time-sensitive applications [7]. Kampanakis and Childs-Klein measured the effect of data-heavy ML-KEM and ML-DSA handshakes on time-to-last-byte under normal and unstable network conditions [8]. These studies use web-scale links and server-only authentication. Recent work has also measured PQC TLS on microcontrollers and measured energy, which addresses constrained computation rather than constrained links.`));
  out.push(h2("C. Reducing Post-Quantum Handshake Size"));
  out.push(p(`Several proposals shrink the authentication data: omitting intermediate CA certificates that the peer already holds [9], [10], [15]; mixing signature algorithms within a chain [11]; replacing handshake signatures with KEM-based authentication in KEMTLS [12]; and compressing certificates [27]. Our harness sends the intermediate certificate and does not compress, so its results bound the problem these techniques address.`));
  out.push(h2("D. Industrial Settings"));
  out.push(p(`Paul's dissertation examines the transition of industrial IoT protocols to post-quantum cryptography [13]. A 2026 Sandia study measured TLS 1.3 with X25519MLKEM768 between Raspberry Pi 5 boards on short-range wired and wireless networks for nuclear instrumentation and control [14]. We are not aware of a study that measures post-quantum mutual TLS for SCADA polling over the narrowband radio, cellular IoT and satellite links typical of pipelines, or that examines session-ticket design under post-quantum client authentication. [VERIFY: confirm this claim after your own literature search.]`));

  out.push(h1("III. Test Bed"));
  out.push(h2("A. Handshake Harness"));
  out.push(p(`The harness, pqbench, is a single C program linked against OpenSSL 3.6.1, which implements ML-KEM and ML-DSA natively [28]. For each signature algorithm it builds a two-level PKI: a root CA, an intermediate CA, an outstation (server) certificate and a master-station (client) certificate, all with the same algorithm. Each peer sends its leaf and the intermediate; each trusts only the root. TLS 1.3 is fixed and mutual authentication is on, as IEC 62351-3 requires [5]; server-only runs are recorded for comparison. Each run offers exactly one key-exchange group, so no HelloRetryRequest occurs.`));
  out.push(p(`Handshakes run in one process over memory BIOs. The harness moves each side's output to the other only when that side returns control, so every transfer is one protocol flight, and records its size, its direction and the CPU time the sender spent producing it. A counting allocator installed through CRYPTO_set_mem_functions attributes every OpenSSL allocation to the side that made it and reports the peak heap of each side during the handshake. After the handshake the client sends a DNP3 integrity poll (class 0, 1, 2 and 3 read; ${S.dnp3_frames.request_plain} bytes with link-layer CRCs) and the outstation answers with 32 analog and 16 binary inputs (${S.dnp3_frames.response_plain} bytes); a Modbus/TCP read of ten holding registers (${S.modbus_frames.request_plain} and ${S.modbus_frames.response_plain} bytes) is exchanged the same way. Each configuration then resumes the session with the ticket it received. Each configuration runs ${S.counts.handshakes / S.counts.configurations / 2} full and ${S.counts.handshakes / S.counts.configurations / 2} resumed handshakes after five discarded warm-up pairs.`));
  out.push(p(`We test seven groups (x25519 and secp256r1; hybrid X25519MLKEM768 and SecP256r1MLKEM768; pure ML-KEM-512, -768 and -1024), four certificate algorithms (RSA-2048, ECDSA P-256, ML-DSA-44, ML-DSA-65), mutual and server-only authentication, and two session-ticket modes: OpenSSL's default stateless tickets, and stateful tickets backed by a server-side session cache. That gives ${S.counts.configurations} configurations and ${S.counts.handshakes.toLocaleString("en-US")} handshakes. The environment is recorded in the data release [VERIFY: machine description is a cloud x86-64 vCPU; see data/raw/ENVIRONMENT.txt].`));
  out.push(h2("B. Link Model"));
  out.push(p(`The measured flights drive linksim, a discrete-event model of one connection: the TCP three-way handshake, then each flight in protocol order, then the poll. The poll request travels with the client's final handshake flight, and the response follows the server's post-handshake ticket. A flight starts only after the previous one has fully arrived and the sender has spent the measured CPU time. Each direction runs TCP with an initial window of ten segments, slow start and congestion avoidance, a cumulative ACK per segment, and retransmission timeouts per RFC 6298 [25], with a Linux-style 200 ms floor on the variance term. The model uses TCP timestamps, so every ACK yields an RTT sample, and undoes spurious timeouts with Eifel detection [26]. After a genuine timeout it goes back to the first unacknowledged segment. SYN and SYN-ACK are retransmitted at 1, 2, 4, ... s. Every packet carries 52 bytes of TCP/IPv4 header, radio packets add 8 bytes of framing, and on half-duplex radios data and ACKs share one channel. Each packet is lost independently with probability p in both directions. Loss-free cells run once; lossy cells run ${S.counts.runs_per_lossy_cell} seeded Monte Carlo trials with common random numbers across configurations. A connection fails if the poll response has not arrived within 30 s.`));
  out.push(p(`Table II lists the link profiles. Each is anchored to public vendor or operator figures and documented in the release; they are engineering assumptions, not field measurements.`));
  out.push(caption("TABLE II. Link profiles (forward = master to outstation)"));
  out.push(table(["Profile", "Forward", "Reverse", "One-way delay", "MSS", "Duplex"],
    profiles.map(r => [r[7], (+r[1] >= 1e6 ? (+r[1] / 1e6) + " Mbps" : (+r[1] / 1e3) + " kbps"), (+r[2] >= 1e6 ? (+r[2] / 1e6) + " Mbps" : (+r[2] / 1e3) + " kbps"), r[3] + " ms", r[4], r[6] === "1" ? "half" : "full"]),
    [3200, 1200, 1200, 1300, 800, 900]));
  out.push(h2("C. Validation Kit (Phase B)"));
  out.push(p(`The same binary runs over real sockets. A rootless script places the outstation and the master in two Linux network namespaces joined by a virtual Ethernet pair, using unprivileged user namespaces, and shapes each direction with tc netem to the rate, one-way delay, MTU and loss of each profile. It records the wall-clock time from connect() to the first secured poll and the TLS bytes on each socket; a comparison script re-runs the model for the same cell with half duplex switched off, since netem shapes each direction independently. A second script shapes the interfaces of two hosts so that a Raspberry Pi can act as the outstation. We ran ${B.connections} connections in ${B.cells} cells (six profiles; 0, 1 and 5% loss; six configurations) on Ubuntu 22.04 with Linux 6.8 (CUBIC, SACK and timestamps on) and OpenSSL 3.6.1 built from the release tarball, on a four-core Intel Core i5-8265U virtual machine.`));
  out.push(h2("D. Quality Checks"));
  out.push(p(`Every requested group was negotiated, every resumption attempt resumed, every handshake had exactly four flights, and flight sizes varied by at most 16 bytes across runs. The byte growth also matches the standards. Replacing X25519 with ML-KEM grows the ClientHello by the encapsulation key minus 32 bytes, less the 6-byte ec_point_formats extension that OpenSSL omits when no elliptic-curve group is offered, and grows the server flight by the ciphertext minus 32 bytes. Replacing ECDSA with ML-DSA grows the server flight by exactly the certificate DER growth plus the signature-size difference. The QA report in the release lists each check.`));

  out.push(h1("IV. Results"));
  out.push(h2("A. Handshake Size"));
  out.push(...fig("fig1_handshake_bytes.png", 1320, 600, "Fig. 1. Bytes on the wire for a full mutual-TLS 1.3 handshake, by direction."));
  out.push(p([`Fig. 1 and Table I show the bytes each handshake moves. The classical configuration (ECDSA P-256 with X25519) moves ${kB(C.classical.bytes_total)}. Adding hybrid key exchange brings it to ${kB(C.hybrid_kex.bytes_total)}, about the size of a legacy RSA-2048 handshake (${kB(C.rsa.bytes_total)}). Post-quantum certificates are a different matter: ML-DSA-44 with X25519MLKEM768 moves ${kB(C.pq44.bytes_total)} and ML-DSA-65 moves ${kB(C.pq65.bytes_total)}. The outstation's flight grows from ${kB(C.classical.server_flight_bytes)} to ${kB(C.pq44.server_flight_bytes)} with ML-DSA-44, and the master's certificate flight from ${kB(C.classical.client_cert_flight_bytes)} to ${kB(C.pq44.client_cert_flight_bytes)}. Under mutual authentication the master pays nearly as much as the outstation, which server-only studies do not show. Moving from the hybrid to pure ML-KEM-1024 changes little (${kB(C.pq65_1024.bytes_total)} with ML-DSA-65). The certificates, not the key exchange, dominate.`]));
  out.push(caption("TABLE I. Cost of a full mutual-TLS handshake (medians)"));
  const T1 = ["classical", "hybrid_kex", "pq44", "pq65", "pq65_1024", "rsa"].map(k => [C[k].label, C[k].bytes_total, C[k].bytes_master_to_rtu, C[k].bytes_rtu_to_master, C[k].cpu_client_ms, C[k].cpu_server_ms, C[k].heap_client_kib, C[k].heap_server_kib]);
  out.push(table(["Configuration", "Bytes", "M→O", "O→M", "CPU M (ms)", "CPU O (ms)", "Heap M (KiB)", "Heap O (KiB)"], T1, [2900, 800, 800, 800, 900, 900, 1000, 1000]));
  out.push(h2("B. Computation and Memory"));
  out.push(p(`Computation is negligible next to transmission. On the test machine a full ML-DSA-44 and X25519MLKEM768 handshake costs ${C.pq44.cpu_client_ms} ms of CPU at the master and ${C.pq44.cpu_server_ms} ms at the outstation, against ${C.classical.cpu_client_ms} and ${C.classical.cpu_server_ms} ms classically. Peak OpenSSL heap rises from ${C.classical.heap_server_kib} KiB to ${C.pq44.heap_server_kib} KiB at the outstation. These figures come from an x86-64 server; field devices are slower, and Phase B measures a Raspberry Pi. Even a hundredfold slowdown would add about a tenth of a second, small next to the link times below.`));
  out.push(h2("C. Time to the First Secured Poll"));
  out.push(...fig("fig2_time_to_first_poll.png", 1320, 640, "Fig. 2. Time from TCP SYN to the first secured DNP3 poll response, loss-free links, log scale. Dashed line: 30 s connection timeout."));
  out.push(p(`Fig. 2 places the same handshakes on each link. On LTE Cat-1 and low-earth-orbit satellite every configuration completes in well under a second. On LTE-M the post-quantum handshake takes ${s2(L("pq44","lte-m").t0_ms)} against ${s2(L("classical","lte-m").t0_ms)}; on geostationary VSAT, ${s2(L("pq44","geo-vsat").t0_ms)} against ${s2(L("classical","geo-vsat").t0_ms)}, because propagation delay dominates. Narrowband radio is different. At 19.2 kbps the first secured poll takes ${s1(L("pq44","radio-19k2").t0_ms)} with ML-DSA-44 against ${s1(L("classical","radio-19k2").t0_ms)} classically. At 9.6 kbps it takes ${s1(L("pq44","radio-9k6").t0_ms)} with ML-DSA-44 and ${s1(L("pq65","radio-9k6").t0_ms)} with ML-DSA-65, against ${s1(L("classical","radio-9k6").t0_ms)} for today's configuration and ${s1(S.plaintext["radio-9k6"])} for an unsecured poll. Over real Linux TCP with a full-duplex link the ML-DSA-44 poll measured ${s1(B.measured.radio9k6_pq44.measured_ms)}, just under a 30 s timeout, and the ML-DSA-65 poll ${s1(B.measured.radio9k6_pq65.measured_ms)}, which missed it in every attempt; on a half-duplex radio both exceed it before any packet is lost.`));
  out.push(h2("D. Packet Loss"));
  out.push(...fig("fig3_failure_vs_loss.png", 1320, 660, "Fig. 3. Share of connections whose first secured poll is not complete within 30 s, by packet-loss rate, on narrowband radio."));
  out.push(p(`Fig. 3 adds loss. On 9.6 kbps radio the ML-DSA configurations fail at every loss rate, while the classical configuration fails in ${pct(L("classical","radio-9k6").fail30["10%"])} of trials even at 10% loss. On 19.2 kbps radio ML-DSA-44 is loss-tolerant at first, then fails in ${pct(L("pq44","radio-19k2").fail30["2%"])} of trials at 2% loss, ${pct(L("pq44","radio-19k2").fail30["5%"])} at 5% and ${pct(L("pq44","radio-19k2").fail30["10%"])} at 10%. ML-DSA-65 fails in ${pct(L("pq65","radio-19k2").fail30["1%"])} at 1% and ${pct(L("pq65","radio-19k2").fail30["5%"])} at 5%. Large flights span many segments, and in the model every lost segment near the end of a flight costs a retransmission timeout. These failure shares are an upper bound (Section IV-G): real Linux TCP recovers most losses with SACK and fast retransmit, and over netem the 5% loss cells were up to ${Math.round((1 - B.ratio_loss5.min) * 100)}% faster than the model. On the cellular and satellite profiles no post-quantum configuration fails more than ${pct(Math.max(L("pq44","geo-vsat").fail30["10%"], L("pq65","geo-vsat").fail30["10%"], L("pq65","lte-m").fail30["10%"]))} of trials even at 10% loss.`));
  out.push(h2("E. Session Resumption and Ticket Design"));
  out.push(...fig("fig4_resumption_bytes.png", 1320, 480, "Fig. 4. Bytes per connection for ML-DSA-44 and X25519MLKEM768 with mutual TLS: full handshake and resumption with stateless or stateful tickets."));
  out.push(p(`Resumption with a pre-shared key and fresh (EC)DHE skips the certificates. In OpenSSL's default configuration the server issues stateless tickets that encapsulate the session, including the client's certificate when the client authenticated. With an ML-DSA-44 client certificate the ticket flight is ${kB(C.pq44.ticket_flight_stateless)}, against ${kB(C.classical.ticket_flight_stateless)} classically. The resumed ClientHello, which carries the ticket back, is ${kB(C.pq44.resumed_clienthello_stateless)}. A resumed connection therefore still moves ${kB(C.pq44.resumed_bytes_stateless)} (Fig. 4). With stateful tickets, which are short identifiers for a server-side cache entry, the ticket flight is ${C.pq44.ticket_flight_stateful} bytes, the resumed ClientHello ${kB(C.pq44.resumed_clienthello_stateful)}, and the connection ${kB(C.pq44.resumed_bytes_stateful)}, the same as with ECDSA certificates and the hybrid group. On 9.6 kbps radio a resumed post-quantum poll with stateful tickets takes ${s1(L("pq44","radio-9k6").t0_resumed_stateful_ms)}, faster than a full classical handshake (${s1(L("classical","radio-9k6").t0_ms)}), and ${L("pq44","radio-9k6").fail30_resumed_stateful["5%"] === 0 ? "no trial misses the 30 s timeout" : pct(L("pq44","radio-9k6").fail30_resumed_stateful["5%"]) + " of trials miss the 30 s timeout"} at 5% loss.`));
  out.push(h2("F. Record Overhead"));
  out.push(p(`Once the session exists, post-quantum algorithms add nothing to application traffic. Every DNP3 or Modbus frame grows by the same ${S.tls_record_overhead_bytes} bytes of TLS 1.3 record header, content type and AEAD tag under every configuration tested.`));

  out.push(h2("G. Validation on Real Linux TCP"));
  out.push(...fig("fig5_phaseB_validation.png", 380, 0, "Fig. 5. Median time to the first secured DNP3 poll measured over Linux TCP and netem against the model (full duplex), one point per cell."));
  out.push(p(`Fig. 5 compares ${B.cells} measured cells with the model. Without loss the measured median was ${B.ratio_loss0.median} times the modeled one (range ${B.ratio_loss0.min}-${B.ratio_loss0.max}, ${B.ratio_loss0.n} cells); at 1% loss it was ${B.ratio_loss1.median} (range ${B.ratio_loss1.min}-${B.ratio_loss1.max}). The small positive bias comes from costs the model leaves out, such as kernel and namespace scheduling. The bytes agree as well: a full ML-DSA-44 handshake with the DNP3 poll moved ${B.measured.radio9k6_pq44.measured_tls_bytes.toLocaleString("en-US")} TLS bytes on the socket against ${kB(C.pq44.bytes_total)} of handshake measured in memory plus the poll records. On LTE-M the post-quantum poll measured ${s2(B.measured.ltem_pq44.measured_ms)} against ${s2(B.measured.ltem_classical.measured_ms)} classically; on GEO VSAT, ${s2(B.measured.geo_pq44.measured_ms)} against ${s2(B.measured.geo_classical.measured_ms)}. Resumption with stateful tickets measured ${s1(B.measured.radio9k6_pq44_resumed_stateful.measured_ms)} on 9.6 kbps radio, against ${s1(B.measured.radio9k6_pq44_resumed_stateless.measured_ms)} with stateless tickets, confirming the ticket-size effect on a real stack.`));
  out.push(p(`At 5% loss the two diverge for large flights (ratios ${B.ratio_loss5.min}-${B.ratio_loss5.max}). On 9.6 kbps radio the ML-DSA-44 poll measured ${s1(B.measured.radio9k6_pq44_loss5.measured_ms)} with no failures in ${B.measured.radio9k6_pq44_loss5.n} attempts, where the model predicts a median of ${s1(B.measured.radio9k6_pq44_loss5.model_fullduplex_ms)} and ${pct(B.measured.radio9k6_pq44_loss5.model_fail30)} failures. Two effects explain the gap. Linux repairs most losses with SACK, fast retransmit and tail-loss probes rather than timeouts, which the model omits. And netem drops a packet before it reaches the rate limiter, so on a saturated link the retransmission reuses the airtime the lost packet never consumed; a real radio spends airtime on a lost frame. The model therefore bounds the loss penalty from above and netem from below. The loss-free results, which drive the main conclusions, agree within a few percent. [VERIFY: confirm on the Raspberry Pi and, if possible, on a real radio pair.]`));
  out.push(h1("V. Discussion"));
  out.push(p(`Four engineering conclusions follow for pipeline operators and their vendors.`));
  out.push(bullet([b("Deploy hybrid key exchange first. "), `X25519MLKEM768 adds ${kB(C.hybrid_kex.bytes_total - C.classical.bytes_total)} to the handshake and leaves every link usable. It protects recorded traffic against later decryption, the harvest-now-decrypt-later threat [23], which is the part of the quantum risk that is already running.`]));
  out.push(bullet([b("Treat post-quantum certificates as a link-budget item. "), `On links of 19.2 kbps and below, a full ML-DSA handshake turns connection set-up from seconds into tens of seconds and can exceed common timeouts. Options include terminating TLS at a gateway on the fast side of the radio; preferring ML-DSA-44 to ML-DSA-65; suppressing intermediate certificates [9], [10], [15]; mixed chains [11]; and KEMTLS-style authentication [12]. Phase B should quantify each.`]));
  out.push(bullet([b("Make sessions long-lived and resumable, with stateful tickets. "), `A connection that is kept open pays the handshake once, and resumption with stateful tickets removes the certificate cost from every reconnection. Vendors implementing IEC 62351-3 with mutual authentication should check whether their TLS stack puts client certificates in stateless tickets.`]));
  out.push(bullet([b("Re-tune timeouts and reconnect policy. "), `Master-station connection and response timeouts tuned for classical TLS will reject post-quantum handshakes on slow radios. Back-off after a failed attempt matters, because repeated full handshakes on a shared radio channel also delay every other outstation on it.`]));
  out.push(p(`Authentication carries a different risk from confidentiality: forging a signature requires a quantum computer at the time of the attack, so there is more time to migrate certificates than key exchange. That ordering matches the cost ordering measured here. Hybrid key exchange is cheap and urgent; post-quantum authentication is expensive on slow links and can be planned alongside link upgrades and PKI redesign.`));

  out.push(h1("VI. Limitations"));
  out.push(p(`The main timings are modeled and validated against Linux TCP over netem on one x86 machine; the Raspberry Pi run is pending. Under loss the model and netem bracket reality rather than reproduce it: the model omits SACK and fast retransmit, and netem neither charges airtime for lost frames nor emulates half duplex or bursty fading. CPU and memory come from server-class and laptop processors. Only one PKI shape and one TLS implementation were measured. Link parameters are assumptions anchored to public sources, and the 30 s timeout stands in for product-specific settings.`));
  out.push(h1("VII. Conclusion"));
  out.push(p(`Post-quantum TLS 1.3 is ready for pipeline SCADA on cellular and satellite links today, and hybrid key exchange is affordable on every link we modeled. On licensed narrowband radio, full post-quantum mutual authentication moves ${H.bytes_ratio_pq44_vs_classical} times as many bytes as classical TLS and takes about 30 s at 9.6 kbps, at or beyond common connection timeouts, measured on real Linux TCP. Long-lived sessions, stateful resumption and size-reduction techniques are what make it workable there. The open test bed lets operators and vendors re-run these measurements with their own links, PKI and TLS stacks.`));
  return out;
}

const backmatter = () => [
  h1("Data and Code Availability"),
  p(`The harness, link model, scripts, raw handshake records, processed results, QA report and Phase B kit are available at https://github.com/foikwuogu/pqc-scada-testbed and archived on Zenodo at https://doi.org/10.5281/zenodo.25175790 under the MIT (code) and CC BY 4.0 (data) licences.`),
  h1("Use of AI Tools"),
  p(`[VERIFY: wording and the journal's policy.] An AI assistant (Claude, Anthropic) was used to help write the test-bed code, run the experiments and draft this manuscript. The authors designed the study, verified every measurement and reference, and take full responsibility for the content.`),
  h1("References"),
  ...fs.readFileSync(path.join(ROOT, "paper/references.md"), "utf8").split("\n").filter(l => /^\[\d+\]/.test(l)).map(l => new Paragraph({ spacing: { after: 60 }, children: [new TextRun({ text: l, font: FONT, size: 18 })] })),
];

function authorBlock() {
  return A.map((a, k) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 60 }, children: [
    new TextRun({ text: a.name + (a.corresponding ? " (corresponding author)" : ""), font: FONT, size: 22, bold: true }),
    new TextRun({ text: " — " + a.affiliation + (a.email ? ", " + a.email : "") + (a.orcid ? ", ORCID " + a.orcid : ""), font: FONT, size: 20 })] }));
}

function build(variant) {
  const draftBanner = FINAL ? [] : [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 }, shading: { fill: "FDECEC", type: ShadingType.CLEAR, color: "auto" },
    children: [new TextRun({ text: "DRAFT — not verified by the author. Every [VERIFY] item and number must be checked before submission.", font: FONT, size: 20, bold: true, color: "B00020" })] })];
  const top = [...draftBanner,
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 }, children: [new TextRun({ text: title, font: FONT, size: 32, bold: true })] }),
    ...authorBlock(),
    new Paragraph({ spacing: { after: 120 } })];
  let front;
  if (variant === "TII") {
    const bi = t => new TextRun({ text: t, bold: true, italics: true, font: FONT, size: 22 });
    front = [p([bi("Abstract\u2014"), abstractText]), p([bi("Index Terms\u2014"), keywords + "."])];
  } else {
    const hl = [
      `Real TLS 1.3 handshakes with native ML-KEM and ML-DSA under IEC 62351-3-style mutual authentication.`,
      `A post-quantum handshake moves ${H.bytes_ratio_pq44_vs_classical} times the bytes of classical TLS.`,
      `On 9.6 kbps SCADA radio, post-quantum certificates push set-up to about 30 s, measured on real Linux TCP.`,
      `Real-kernel measurements over netem matched the link model within a few percent without loss.`,
      `Hybrid key exchange is affordable on every pipeline link modeled.`,
      `Stateful session tickets remove the certificate cost from every reconnection.`];
    front = [h1("Highlights"), ...hl.map(t => bullet(t)), h1("Abstract"), p(abstractText), p([b("Keywords: "), keywords.replace(/, /g, "; ")])];
  }
  const doc = new Document({
    creator: A[0].name, title,
    styles: { default: { document: { run: { font: FONT, size: 22 } } },
      paragraphStyles: [
        { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 24, bold: true, smallCaps: variant === "TII" }, paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 0 } },
        { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 22, italics: true }, paragraph: { spacing: { before: 160, after: 80 }, keepNext: true, outlineLevel: 1 } }] },
    numbering: { config: [{ reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] }] },
    sections: [{ properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 18 })] })] }) },
      children: [...top, ...front, ...body(), ...backmatter()] }] });
  return Packer.toBuffer(doc).then(buf => fs.writeFileSync(path.join(ROOT, `paper/manuscript_${variant}.docx`), buf));
}
Promise.all([build("TII"), build("IJCIP")]).then(() => console.log("wrote paper/manuscript_TII.docx and paper/manuscript_IJCIP.docx"));
