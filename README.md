# linkcheck

A tiny, dependency-free link health checker. Give it a list of URLs
and it tells you, for each one, whether the link is still alive:
HTTP status, where redirects land, how many redirects there were, and
how long the answer took.

Built for small site owners, creators and shopkeepers who share a lot
of links — in a bio, on a page, in a message — and want a quick,
honest answer to "are my links still working?" without installing a
heavy tool or signing up for a service.

## Requirements

Python 3.9 or newer. Nothing else — only the standard library.

## Usage

Check a few links directly:

```sh
python3 linkcheck.py https://example.com https://www.python.org
```

Check a list from a file (one URL per line, `#` lines are comments):

```sh
python3 linkcheck.py --file urls.txt
```

Or pipe links in:

```sh
cat urls.txt | python3 linkcheck.py -
```

Output looks like this:

```text
OK    200    412ms  https://example.com
OK    200    689ms  https://httpbin.org/redirect/2  -> https://httpbin.org/get (2 redirects)
FAIL  404    301ms  https://example.com/this-page-is-gone

2/3 links healthy
```

Machine-readable output for scripts and spreadsheets:

```sh
python3 linkcheck.py --json --file urls.txt
python3 linkcheck.py --csv  --file urls.txt > report.csv
```

Useful flags:

| Flag | Meaning |
| --- | --- |
| `--timeout SECONDS` | How long to wait per link (default 10) |
| `--workers N` | Parallel checks (default 8; use 1 to go gently) |
| `--json` / `--csv` | Output format instead of the table |

The exit code is `0` when every link is healthy, `1` when at least
one link is broken or unreachable, and `2` on usage errors — so it
drops cleanly into cron jobs and CI:

```sh
python3 linkcheck.py --file urls.txt || echo "a link broke, please look"
```

## How it checks

- Sends a `HEAD` request first; if a server refuses `HEAD`
  (405/501) or the request fails, it retries once with `GET`.
- Follows redirects and reports the final URL and redirect count.
- A link is "healthy" when the final status is 2xx or 3xx.
  4xx/5xx answers and unreachable hosts are reported as failures
  with the reason, never silently skipped.
- URLs without a scheme are treated as `https://…`.

## Tests

```sh
python3 -m unittest -v
```

The tests start a local HTTP server, so they run fully offline.

## Example

`urls.example.txt` in this repository shows the file format. Try:

```sh
python3 linkcheck.py --file urls.example.txt
```

## License

MIT — see [LICENSE](LICENSE). Use it, copy it, improve it.

## About

Maintained by Kamal Kumar. Issues and pull requests are welcome;
small, focused changes are easiest to review.
