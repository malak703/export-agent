# Export Intelligence

Single-user export management and market intelligence for a tyre exporter. The platform is being built in phases from the source brief in [PLAN.md](PLAN.md).

## Start locally

1. Install Docker Desktop for Windows and wait for its Linux engine to finish starting.
2. Copy `.env.example` to `.env`; use a long alphanumeric password for PostgreSQL and the same password in `DATABASE_URL`. Replace `JWT_SECRET` with a random secret. Keep `CADDY_SITE=http://localhost` locally; set it to your hostname (without `http://`) for HTTPS deployment.
3. In PowerShell, run `docker compose up --build` from the repository directory.
4. Open `http://localhost` (frontend) and `http://localhost/api/health` (API health).
5. Generate an Argon2 admin hash with `docker compose exec api python -m app.auth`, put the hash in `ADMIN_PASSWORD_HASH`, set `ADMIN_USERNAME`, then recreate the API with `docker compose up -d --force-recreate api`.

The API applies its initial Alembic migration at startup. PostgreSQL is only reachable inside the Compose network. Anthropic, Tavily, Firecrawl, and email credentials are optional until those features are configured. The data page requires the admin login hash before uploads and product data can be accessed.

## Financial calculation rules

All calculations in `backend/app/calculations` are plain Python. Landed cost requires explicit country tax bases and rates; defaults are zero and must not be treated as customs guidance. Market prices and rates are not fabricated by the application.

## Current implementation

The foundation now includes the Compose stack, health endpoint, single-user JWT cookie login, an initial database migration, product workbook import, market configuration, deterministic tyre-size normalization, and initial finance functions. Market research, full tax-basis coverage, optimizer, reporting, and deployment automation are still to be built.

## Run the backend tests

`docker compose --profile test run --build --rm api-tests`

## Market evidence workflow

Start Docker Compose as described above and sign in. Home shows observed market offers across all countries above your own product pricing. Search by brand, market, tyre, supplier domain, or currency. The source link opens the original listing. A fitted retail offer is displayed separately from an FOB benchmark.

```mermaid
flowchart LR
  Products --> Discovery
  Tavily --> Discovery
  Discovery --> Batches[(PostgreSQL source batches)]
  Batches --> Extraction
  Firecrawl --> Extraction
  Extraction --> Matching
  Matching --> Observations[(Price observations)]
  Observations --> Dashboard
  Observations --> Excel
```

With a signed-in session, POST /api/research/discover/AE/Hankook saves the query, retrieval date, URLs, titles and bounded provider content. POST /api/research/extract/AE/Hankook reprocesses that batch without running Tavily again. Firecrawl may be called once for a qualifying source. Substitute another configured country code or brand. The background study uses the same stages. GET /api/research/observations returns the cross-market evidence view. Batch identity includes month and product-specification signature. Reuse of the settings table requires no schema migration for this iteration.

Implementation files: backend/app/api/research.py (stage orchestration), backend/app/tools/verified_offers.py and catalogue.py (matching), firecrawl_page.py (acquisition), frontend/app/market/ObservedPrices.tsx (evidence display).

Deep Search Graph evaluation: the name matches a closed ScrapeGraphAI feature request (https://github.com/ScrapeGraphAI/Scrapegraph-ai/issues/260). That issue does not establish a hosted endpoint, model contract, or price. The implemented alternative links query, retrieved sources and matched observations using existing providers. Automatic approximate-match pricing, dated FX conversion, a curated manufacturer SKU catalogue and historical source-batch retention management remain outstanding.
# Monthly retailer collection

The market study worker reads public product catalogues from Tyre ChapChap (Kenya) and EMPT Maroc (Morocco). To run these two retailers independently, use `docker compose exec worker python -m app.jobs.retail_catalogues`. Each successful market/brand run is cached for the UTC calendar month. The collector stores in-stock, single-price products that match a proposed tyre's size, load index, speed rating, XL and run-flat flags.

The GitHub Actions workflow runs on the first day of each month at 03:17 UTC and supports manual dispatch. Enable Actions on the repository's default branch. Set the repository Actions secret `DATABASE_URL` to the same initialized PostgreSQL database as the app. For Neon with this project's psycopg driver, use a connection string starting with `postgresql+psycopg://` and keep its SSL parameters. The database must already contain the application's migrations, proposed tyres and markets. A runner hosted by GitHub cannot reach a database bound to localhost on your PC.

The Excel **Monthly comparisons** sheet compares matching variants within each market, currency and price basis. It uses the newest observation for each product URL per month. Groups with at least four offers exclude values outside 1.5 times the interquartile range before taking the median. The previous observed month is shown alongside the price movement.

Optional country settings under `config` are `local_per_usd_by_month` (month to local currency units per USD), `fitting_fee_per_tyre` (local currency), `asking_discount_pct` and `alert_threshold_pct`. Populate these with approved inputs. An absent adjustment keeps the original price basis. A missing FX rate leaves USD blank. Crossing the configured movement threshold flags a row in the workbook.
