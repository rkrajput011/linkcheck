#!/usr/bin/env python3
"""linkcheck - a tiny, dependency-free link health checker.

Check a list of URLs and report, for each one: HTTP status, final URL
after redirects, number of redirects, and response time. Built for
small site owners who want a quick, honest answer to "are my links
still alive?" without installing anything.

Usage:
    python3 linkcheck.py https://example.com https://example.org
    python3 linkcheck.py --file urls.txt
    cat urls.txt | python3 linkcheck.py -
    python3 linkcheck.py --json https://example.com
    python3 linkcheck.py --csv --file urls.txt > report.csv

Exit code is 0 when every link is healthy (2xx/3xx final status),
1 when at least one link is broken or unreachable, 2 on usage errors.
Only the Python standard library is used (Python 3.9+).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass

USER_AGENT = "linkcheck/1.0 (+https://github.com) python-urllib"
DEFAULT_TIMEOUT = 10.0
DEFAULT_WORKERS = 8


@dataclass
class Result:
    url: str
    ok: bool
    status: int | None
    final_url: str | None
    redirects: int
    elapsed_ms: int
    error: str | None = None


class _RedirectCounter(urllib.request.HTTPRedirectHandler):
    """Counts redirects while letting urllib follow them."""

    def __init__(self) -> None:
        super().__init__()
        self.count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.count += 1
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _request(url: str, method: str, timeout: float):
    counter = _RedirectCounter()
    opener = urllib.request.build_opener(counter)
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(req, timeout=timeout) as resp:
            # Read a little so slow bodies do not stall the check.
            resp.read(1024)
            return resp.status, resp.geturl(), counter.count
    except urllib.error.HTTPError as exc:
        # A real HTTP answer (404, 500, ...). That is a result, not a crash.
        return exc.code, exc.geturl() or url, counter.count


def check_url(url: str, timeout: float = DEFAULT_TIMEOUT) -> Result:
    url = url.strip()
    if not url:
        return Result(url, False, None, None, 0, 0, "empty url")
    if "://" not in url:
        url = "https://" + url
    start = time.monotonic()
    try:
        try:
            status, final_url, redirects = _request(url, "HEAD", timeout)
            if status in (405, 501):
                # Some servers refuse HEAD; retry once with GET.
                status, final_url, redirects = _request(url, "GET", timeout)
        except (urllib.error.URLError, TimeoutError, OSError):
            status, final_url, redirects = _request(url, "GET", timeout)
    except Exception as exc:  # DNS failure, TLS error, timeout, ...
        elapsed = int((time.monotonic() - start) * 1000)
        return Result(url, False, None, None, 0, elapsed, f"{type(exc).__name__}: {exc}")
    elapsed = int((time.monotonic() - start) * 1000)
    ok = 200 <= status < 400
    return Result(url, ok, status, final_url, redirects, elapsed)


def check_all(urls, timeout=DEFAULT_TIMEOUT, workers=DEFAULT_WORKERS):
    urls = [u.strip() for u in urls if u and u.strip() and not u.strip().startswith("#")]
    if workers <= 1 or len(urls) <= 1:
        return [check_url(u, timeout) for u in urls]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda u: check_url(u, timeout), urls))


def _print_table(results) -> None:
    for r in results:
        mark = "OK  " if r.ok else "FAIL"
        status = str(r.status) if r.status is not None else "  - "
        extra = ""
        if r.error:
            extra = f"  ({r.error})"
        elif r.final_url and r.final_url != r.url:
            extra = f"  -> {r.final_url} ({r.redirects} redirect{'s' if r.redirects != 1 else ''})"
        print(f"{mark} {status:>4} {r.elapsed_ms:>6}ms  {r.url}{extra}")
    good = sum(1 for r in results if r.ok)
    print(f"\n{good}/{len(results)} links healthy")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="linkcheck",
        description="Check whether a list of links is still alive.",
    )
    parser.add_argument("urls", nargs="*", help="URLs to check ('-' reads from stdin)")
    parser.add_argument("-f", "--file", help="file with one URL per line (# = comment)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                        help=f"seconds to wait per link (default {DEFAULT_TIMEOUT})")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS,
                        help=f"parallel checks (default {DEFAULT_WORKERS})")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    parser.add_argument("--csv", action="store_true", help="print CSV instead of a table")
    args = parser.parse_args(argv)

    urls = []
    for u in args.urls:
        if u == "-":
            urls.extend(sys.stdin.read().splitlines())
        else:
            urls.append(u)
    if args.file:
        try:
            with open(args.file, encoding="utf-8") as fh:
                urls.extend(fh.read().splitlines())
        except OSError as exc:
            print(f"linkcheck: cannot read {args.file}: {exc}", file=sys.stderr)
            return 2
    urls = [u.strip() for u in urls if u.strip() and not u.strip().startswith("#")]
    if not urls:
        parser.print_usage(sys.stderr)
        print("linkcheck: no URLs given", file=sys.stderr)
        return 2

    results = check_all(urls, timeout=args.timeout, workers=args.workers)

    if args.json:
        print(json.dumps([asdict(r) for r in results], indent=2))
    elif args.csv:
        writer = csv.writer(sys.stdout)
        writer.writerow(["url", "ok", "status", "final_url", "redirects", "elapsed_ms", "error"])
        for r in results:
            writer.writerow([r.url, r.ok, r.status or "", r.final_url or "",
                             r.redirects, r.elapsed_ms, r.error or ""])
    else:
        _print_table(results)

    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
