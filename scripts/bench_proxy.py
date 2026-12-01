#!/usr/bin/env python3
"""Measure the proxy's throughput and added latency (a developer tool, not a CLI command).

python scripts/bench_proxy.py                          # 2000 small calls over 8 threads
python scripts/bench_proxy.py --concurrency 1         # per-call overhead
python scripts/bench_proxy.py --size 8000000 --calls 50 --concurrency 4   # large bodies
python scripts/bench_proxy.py --json                  # machine-readable

Runs the same workload twice, in this process and on a throwaway HOME: straight to a fake
TLS upstream, then through ``awsemu.proxy.ProxyServer`` (calls log included). Each thread
has its own keep-alive ``http.client`` connection (no SDK: we measure the proxy).
Memory is the growth of this process's resident set during each run on Linux, of its
high-water mark on macOS (so only growth past the earlier peak shows), and n/a on Windows
(the upstream and the clients live here too, so compare the two modes, not absolutes).
Needs the ``cryptography`` package (the test dependencies have it).
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import ssl
import statistics
import sys
import shutil
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def _isolate() -> Path:
    """A temp HOME, before awsemu is imported, so ~/.aws is never touched."""
    home = Path(tempfile.mkdtemp(prefix="awsemu-bench-"))
    for var in ("HOME", "USERPROFILE"):
        os.environ[var] = str(home)
    os.environ.pop("AWSEMU_HOME", None)
    return home


def _rss_now() -> int:
    """Resident set in bytes now (Linux), else the high-water mark (0 if unknown)."""
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        pass
    try:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024
    except ImportError:  # Windows
        return 0


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True  # headers and body are two writes: no 40 ms Nagle stalls

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        remaining = n
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 1 << 20))
            if not chunk:
                break
            remaining -= len(chunk)
        body = b"x" * n if n > 100_000 else b"{}"  # large calls get a body of the same size back
        self.send_response(200)
        self.send_header("Content-Type", "application/x-amz-json-1.0")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST


class _Upstream(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, folder: Path):
        from awsemu.paths import InstanceFiles
        from tests.fake_emulator import make_cert

        cert, key = folder / "cert.pem", folder / "key.pem"
        make_cert(cert, key)
        super().__init__(("127.0.0.1", 0), _Handler)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        self.socket = ctx.wrap_socket(self.socket, server_side=True)
        self.port = self.server_address[1]
        files = InstanceFiles(self.port)
        files.dir.mkdir(parents=True)
        files.ca.write_bytes(cert.read_bytes())
        threading.Thread(target=self.serve_forever, daemon=True).start()


def _body(size: int) -> bytes:
    base = {"TableName": "bench", "Item": {"id": {"S": "1"}, "pad": {"S": ""}}}
    overhead = len(json.dumps(base))
    base["Item"]["pad"]["S"] = "x" * max(0, (size or 200) - overhead)
    return json.dumps(base).encode()


def _percentile(values: list[float], p: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(len(s) * p))]


def run_load(port: int, ca: Path, calls: int, concurrency: int, size: int) -> dict:
    body = _body(size)
    headers = {
        "Content-Type": "application/x-amz-json-1.0",
        "X-Amz-Target": "DynamoDB_20120810.PutItem",
        "Authorization": (
            "AWS4-HMAC-SHA256 Credential=test/20260101/us-east-1/dynamodb/aws4_request, "
            "SignedHeaders=host;x-amz-date, Signature=" + "0" * 64
        ),
        "X-Amz-Date": "20260101T000000Z",
    }
    ctx = ssl.create_default_context(cafile=str(ca))
    per_thread = [calls // concurrency + (1 if i < calls % concurrency else 0) for i in range(concurrency)]
    latencies: list[float] = []
    errors: list[str] = []
    lock = threading.Lock()
    ready = threading.Barrier(concurrency + 1)

    def call(conn: http.client.HTTPSConnection) -> None:
        conn.request("POST", "/", body=body, headers=headers)
        resp = conn.getresponse()
        resp.read()
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status}")

    def worker(n: int) -> None:
        mine: list[float] = []
        conn = http.client.HTTPSConnection("127.0.0.1", port, context=ctx, timeout=60)
        try:
            call(conn)  # untimed: the TLS handshakes (here and the proxy's upstream one) happen now
            ready.wait()
            for _ in range(n):
                t0 = time.perf_counter()
                call(conn)
                mine.append((time.perf_counter() - t0) * 1000)
        except threading.BrokenBarrierError:
            pass
        except Exception as e:
            with lock:
                errors.append(repr(e))
            ready.abort()
        finally:
            conn.close()
            with lock:
                latencies.extend(mine)

    threads = [threading.Thread(target=worker, args=(n,)) for n in per_thread]
    for t in threads:
        t.start()
    rss0 = _rss_now()
    peak = [rss0]
    stop = threading.Event()

    def sample() -> None:
        while not stop.is_set():
            peak[0] = max(peak[0], _rss_now())
            stop.wait(0.01)

    sampler = threading.Thread(target=sample, daemon=True)
    sampler.start()
    try:
        ready.wait()
    except threading.BrokenBarrierError:
        pass  # a worker failed: its error is reported below
    t0 = time.perf_counter()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - t0
    stop.set()
    sampler.join()
    peak[0] = max(peak[0], _rss_now())
    if errors:
        raise SystemExit("bench failed: " + "; ".join(sorted(set(errors))))
    return {
        "calls": len(latencies),
        "calls_per_s": round(len(latencies) / elapsed, 1),
        "p50_ms": round(statistics.median(latencies), 3),
        "p95_ms": round(_percentile(latencies, 0.95), 3),
        "p99_ms": round(_percentile(latencies, 0.99), 3),
        "rss_growth_mb": round(max(0, peak[0] - rss0) / 1e6, 1) if rss0 else None,
    }


def bench(calls: int, concurrency: int, size: int) -> dict:
    home = _isolate()
    from awsemu.paths import InstanceFiles
    from awsemu.proxy import ProxyServer

    upstream = proxy = None
    try:
        upstream = _Upstream(home)
        proxy = ProxyServer(upstream.port, 0, calls_file=home / "calls.jsonl", admin_token=None)
        proxy.start_thread()
        ca = InstanceFiles(upstream.port).ca
        warm = max(concurrency, 4)
        run_load(upstream.port, ca, warm, min(concurrency, warm), min(size, 1000))
        run_load(proxy.port, proxy.files.ca, warm, min(concurrency, warm), min(size, 1000))
        direct = run_load(upstream.port, ca, calls, concurrency, size)
        proxied = run_load(proxy.port, proxy.files.ca, calls, concurrency, size)
    finally:
        for server in (proxy, upstream):
            if server is not None:
                server.shutdown()
                server.server_close()
        shutil.rmtree(home, ignore_errors=True)
    proxied["added_p50_ms"] = round(proxied["p50_ms"] - direct["p50_ms"], 3)
    return {
        "calls": calls,
        "concurrency": concurrency,
        "size": len(_body(size)),
        "direct": direct,
        "proxy": proxied,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Benchmark the awsemu proxy against a fake upstream.")
    ap.add_argument("--calls", type=int, default=2000, help="calls per mode (default 2000)")
    ap.add_argument("--concurrency", type=int, default=8, help="client threads (default 8)")
    ap.add_argument("--size", type=int, default=200, help="request body bytes (default 200)")
    ap.add_argument("--json", action="store_true", help="print JSON")
    args = ap.parse_args(argv)
    if args.calls < 1 or args.concurrency < 1 or args.concurrency > args.calls:
        ap.error("need 1 <= --concurrency <= --calls")
    result = bench(args.calls, args.concurrency, args.size)
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print(f"{result['calls']} calls x {result['concurrency']} threads, {result['size']} byte bodies")
    for mode in ("direct", "proxy"):
        r = result[mode]
        rss = "n/a" if r["rss_growth_mb"] is None else f"+{r['rss_growth_mb']} MB"
        print(
            f"{mode:7} {r['calls_per_s']:9.1f} calls/s   p50 {r['p50_ms']:8.3f}  p95 {r['p95_ms']:8.3f}"
            f"  p99 {r['p99_ms']:8.3f} ms   RSS {rss}"
        )
    print(f"added latency (p50): {result['proxy']['added_p50_ms']} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
