# AF Strategic Stock Screener

Company fundamentals and filing activity for a watchlist, built only from **SEC EDGAR** public data
(`company_tickers.json`, `data.sec.gov` XBRL companyfacts and submissions). Python 3.11+ standard library; no API keys.

> **Not investment advice.** Figures are as reported in SEC filings and are identical for every viewer. No recommendations.

## Run
    python3 run.py refresh                 # screener + digest (what the scheduler runs)
    python3 run.py screener                # out/data.json, out/dashboard.html (+ out/assets/Inter font)
    python3 run.py digest [--days N] [--all] [--dry-run]   # out/digest-YYYY-MM-DD-HHMM.md, new filings only
    make test lint                         # unittest (offline) + ruff (pip install ruff)

Exit codes: 0 ok (individual ticker failures are logged and shown, not fatal), 1 every ticker failed, 2 config error.

## Configuration
`settings.toml` holds defaults; any `SCREENER_*` env var (or a local `.env`, see `.env.example`) overrides it:
watchlist, SEC User-Agent contact, rate limit, cache dir/TTLs, output/log dirs, log level, digest window.
SEC needs no secrets; `.env` is git-ignored and must never be committed.

## SEC fair access
- User-Agent is validated at startup (`<organization/app> <contact email>`); runs refuse to start without it.
- Token-bucket rate limiter, default 5 req/s, hard cap 10 req/s (SEC limit).
- 429/5xx and network errors: exponential backoff with jitter, honors `Retry-After`, max 5 retries; 4xx is not retried.
- Cache (`cache/`): atomic writes (temp file + rename); TTLs facts 24 h, submissions 6 h, tickers 7 d;
  if a refresh fails, the last good cached copy is served (stale-on-error) and logged.

## Outputs
- `out/data.json`: data contract for any front-end (see `docs/DATA_CONTRACT.md`).
- `out/dashboard.html`: iPhone-first design (Morgan spec): white / #000 dark via prefers-color-scheme, up #00C805,
  down #FF5000, Inter subset (`assets/Inter-subset.woff`, 53 KB), sticky collapsing title, swipeable stat strip,
  list rows with monotone sparklines + sign-colored pills, bottom-sheet detail on phones / side panel on desktop with a
  scrubbable quarterly chart, filings and fundamentals. Stale badge when cached data was served after a failed refresh.
- URL state: `?expand=AAPL`, `?preset=margin|growth|lev|mega`, `?sort=rev_yoy`, `?theme=dark|light` (preview), `?scrub=0.7`.
- `logs/screener.jsonl`: JSON-lines logs (ts, level, logger, msg, context).

## Scheduling (local, not enabled)
cron (weekdays 7:15 AM ET, after SEC overnight updates):

    15 7 * * 1-5 cd /workspace/projects/edgar-screener && /usr/bin/python3 run.py refresh >> logs/cron.log 2>&1

systemd user timer: see `deploy/systemd/afss-refresh.{service,timer}`; install with
`cp deploy/systemd/* ~/.config/systemd/user/ && systemctl --user enable --now afss-refresh.timer` (not done on this box).

## Layout
`config.py` settings · `edgar.py` SEC client (rate limit, retry, cache) · `metrics.py` XBRL extraction ·
`screener.py` build/contract/render · `digest.py` filing digest · `logutil.py` JSON logs · `run.py` entrypoint ·
`dashboard_template.html` · `assets/` (Inter subset, OFL) · `names.py` (display names) · `backups/` (earlier dark/light designs) · `tests/` + `fixtures/` (offline) · `docs/`.
Hosting options: `docs/HOSTING.md` (any deploy requires Alam's approval, then Parker QA and Casey review).
