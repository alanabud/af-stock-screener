# out/data.json contract (schema_version 1.2)

Top level: `schema_version`, `product`, `generated_at` (ISO 8601 with offset), `source`, `disclaimer`, `units`, `companies[]`.

Each company (all keys always present; `null` when not available):

| field | type | meaning |
|---|---|---|
| ticker, name, cik | string | SEC ticker map; `cik` is the currently mapped filer |
| display_name | string | human-readable name (curated map, else cleaned SEC title) |
| cik_used | string | filer whose financials were used (legacy fallback, e.g. XOM -> 0000034088) |
| status | "ok" \| "error" | per-ticker result; `error` holds the message when status is "error" |
| note | string | display note (e.g. legacy filer used) |
| fy_end | date | end of latest 10-K fiscal year |
| rev_tag | string | XBRL revenue concept used |
| revenue, net_income, fcf | USD | latest fiscal year; fcf = operating cash flow - capex |
| margin, op_margin, rev_yoy | percent | net margin, operating margin, revenue growth vs prior FY |
| eps_diluted | USD/share | latest FY diluted EPS |
| de | ratio | long-term debt / stockholders' equity (latest balance sheet) |
| ttm_end, ttm_revenue, ttm_net_income | date, USD | sum of 4 contiguous quarters (Q4 derived from FY when needed) |
| last_q_end, last_q_rev | date, USD | most recent discrete quarter |
| shares | shares | cover-page shares outstanding, summed across classes |
| stale | bool | true if any of this company's data was served from cache after a failed SEC refresh |
| filings | [{form, date, url}] | latest 5 10-K/10-Q/8-K with sec.gov document links |
| series.annual_revenue, series.quarterly_revenue | [{period_end, value}] | up to 6 FY / 8 quarters |

Breaking changes bump `schema_version`. Figures are as filed. Not investment advice.
