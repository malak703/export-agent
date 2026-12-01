# Tyre Market Intelligence system audit

1 December 2026. Scope includes the local deployment, current source, the November research cache, one fresh paid basic search, and isolated tests with synthetic prices. The audit did not populate production with test observations.

## Finding

The first demonstrated loss happens **before database insertion**. The collector searches for brand-level catalogues. Its query contains no uploaded tyre size, load index or speed rating. The extractor then requires exactly those attributes plus currency and a single amount in almost the same line. The dashboard and Excel receive an empty observation table. Even successful future observations would feed the Market prices sheet but would not automatically supply the Home Hankook reference.

November held 139 cache entries reporting 695 result slots and zero offers. These cover **138 distinct combinations out of 140**, including two cache versions for one pair. Ghana/Kumho and Ghana/Nexen were absent. The historical cache cannot distinguish inaccessible pages, empty bodies, wrong markets and parser rejections. Assigning a single rejection reason to all 695 would exceed the evidence.

## Execution trace

| Operation | Component | Data and handoff |
|---|---|---|
| Login and entry | Caddy, Next.js, FastAPI auth | Cookie protects API calls. Home redirects to the pricing dashboard. |
| Upload | Data page, api/data.py, tools/excel_reader.py | Excel/CSV preview and confirmation. Header mapping and deterministic normalization write Product records. Research uses only rows with a size, load index and speed. |
| Coverage | Migration 0003, settings API, research.TIERS | 20 active market codes, including CG and CD, and seven brands. Tiers are also hardcoded in the research module. |
| Orchestration | frontend/app/research/page.tsx and jobs/collect_offers.py | Browser iterates market and brand requests. CLI separately iterates brands and markets. The Compose scheduler sleeps. Closing the browser interrupts that run. No automatic monthly collection, persistent per-stage queue, or retry schedule connects these paths. |
| Discovery | api/research.py | Legacy find/catalogues cache URLs. The current offers route runs its own Tavily basic search, requests raw content, and considers five results. It does not consume those legacy leads or follow links from a catalogue into product pages. |
| Content | Provider raw_content | No application HTTP fetcher, DOM reader, JSON-LD reader, PDF table reader or JavaScript renderer in this path. HTTP(S) prefix check alone does not validate final destination, locale, availability or product identity. A missing raw body has no fallback. Search snippets are excluded. |
| Verification | tools/verified_offers.py | Market domain or title gate, configured currency or selected aliases, one named brand, one size, one positive price, rating after size, exact XL/run-flat flags. Supports a price-only following line. Other structures generally disappear before persistence. |
| AI | llm/client.py, router, cache, token ledger | Separate model wrapper with budget controls. collect_offers never invokes it. No page content reaches an LLM during research. Search provider usage is separate. |
| Storage | SQLAlchemy/Postgres | Accepted observations, source URL, date and original currency are stored. A monthly Setting caches the accepted excerpts and count. Zero-result responses also count as completed. PostgreSQL advisory lock stays held over the provider call. |
| Finance and display | api/data.py, api/finance.py, frontend/app/market | Home fetches product_pricing. Its benchmark comes from Product.hankook_price. No country-aware observation median, USD FX/VAT normalization or safe observed-price fallback. Standalone finance endpoints take explicit inputs. |
| Exports | api/reports.py, api/study.py | Price study uses product pricing. Market prices independently joins observations, countries and brands, with References links. Empty combinations generate coverage rows. Order mix and landed cost include workbook inputs/formulas. A coverage row is not a quote. PowerPoint presents product-level pricing. |

## Measured diagnostic funnel

| Stage | Sample and success rate | Interpretation |
|---|---|---|
| Search API | 1/1 live HTTP 200 | Authenticated UAE/Hankook search returned five results. |
| Source discovery | 5/5 result URLs, 0/5 exact offers | Included brand/category pages, a price article, a redirect URL and a manufacturer truck/bus technical PDF. Discovery quality varies. |
| Page fetching | 5/5 provider bodies nonempty; 2/5 direct HEAD 200, 3/5 HEAD 403 | Independent HEAD requests received 200 from TyreShop and Supermajor, 403 from both PitStopArabia URLs and Hankook. HEAD status does not establish browser GET behavior. |
| PDF | 1/1 supplied supplier PDF decoded with PyMuPDF; 0/1 yielded a price through the existing matcher | Real Bridgestone row split brand, size, rim, rating, retail and net across lines. Its prices lack inline currency. Provider PDF text alone cannot reconstruct that association. |
| Price extraction | 0/5 live pages; 0/695 historical result slots | Four live bodies contained AED text. None had AED and a recognized size on one line. Actual matcher, including its adjacent-line path, accepted zero. |
| Matching | 36 eligible local specs; 0/5 live pages yielded an exact accepted match | Live evidence does not establish a recall percentage against all true market offers. Controlled wrong rating, XL mismatch, foreign market and wrong currency were rejected. |
| Validation | 13/16 controlled source cases behaved as specified after small fix; 12/16 before | Known failures are raw HTML table markup, JSON product data and vertically separated PDF-style cells. A JavaScript shell and an empty body correctly yield no quote; dynamic content acquisition remains missing. |
| Persistence and Excel | 1/1 controlled end-to-end case succeeded | Mock provider returned one exact offer twice plus a snippet-only item. One observation and one price of AED 320 appeared with its source in the reopened workbook. Repeat call used cache. This price is synthetic. |
| Unavailable provider | 1/1 injected network failure returned 502 without caching a success | A failed provider request differs from a successful response with no matches. |
| LLM extraction | No applicable live success rate | Unwired stage. No model call or token expenditure during the diagnostic search. |

Per-URL live measurements are in audit-live.jsonl. Currency-line counts were computed independently of the exact parser. They measure co-location, not prices. Sample size is one fresh market/brand query; historical runs did not retain comparable raw pages.

## Additional correctness and operations gaps

- Generic English queries favour brand information and technical catalogues. No size-specific fallback, approved local distributor registry, country-domain targeting, or multilingual discovery.
- Country-code domains and a country name in a title are weak proxies for sale market. A relevant generic-domain shop may be rejected, while a local domain can advertise cross-border goods.
- Currency parser assumes a narrow set of aliases and English-style separators. Table header currencies, localized amounts, VAT, per-set versus per-tyre basis, sale/old prices, and public retail versus wholesale require explicit evidence.
- Deduplication uses URL, normalized size and amount. Both in-memory and database identity omit load/speed and XL/run-flat. Distinct variants can collapse even when extracted correctly. XL/run-flat are checked but not stored separately on observations.
- The workbook marks a country/brand pair covered after one observation. It cannot report complete coverage per requested product.
- Cached empty runs suppress same-month retry for identical specs. Changing extraction behavior needs a new cache version or targeted invalidation. No historical direct response data to replay the 695 pages.
- The ordinary local test image lacks python-pptx. Full suite initially failed on its import. Combining already-installed test tools with the live API dependencies in a disposable image allowed both Excel and PowerPoint tests to run successfully.

## Changes and verification

No architectural rebuild. Added 16 parameterized cases in backend/tests/test_price_diagnosis.py and two integration tests in test_api_upload.py. Added structured search, discovery, cache, content, extraction, rejection-count, validation, storage and export row logs in research.py, verified_offers.py and study.py. Added one behavioral fix: the corrupted dash class accepted the lower bound of a Unicode price range as an exact price. Restored en/em dash handling and verified the regression. The other three known parser failures are strict expected failures so an improvement becomes visible in CI. Changes were exercised against the source mounted read-only into a disposable test container; the live cache measurement used the previously deployed version.

Full result: **42 passed, 3 expected failures**. audit-tests.log contains the original dependency failure, audit-tests-complete.log the complete run, audit-fixtures.log the controlled pipeline trace. No new dated FX, tax or competitor prices have been inferred. LLM extraction, JS rendering and autonomous PDF ingestion have no operational implementation to certify.

## Prioritized repair plan

1. Keep original result metadata, content status and a bounded content snapshot or hash per URL and run. Persist distinct outcomes for discovery, access, candidate extraction, verified observation, and retryable failure. Backfill missing Ghana combinations after fixing discovery.
2. Pilot targeted queries for representative imported specifications in UAE and Kenya. Find actual distributor SKU pages; keep distinct supplier, retailer, marketplace and technical-document classifications. Measure eligible product pages per request against the present baseline before enabling all 140 pairs.
3. Parse labelled Product/Offer JSON-LD and HTML table cells first. Parse PDF tables by column header and coordinates. Preserve original amount, currency, quantity basis, SKU, variant, date and evidence excerpt. Treat JS rendering as a bounded fallback. If using an LLM, send only the unresolved product block and require verifiable source spans.
4. Separate exact, near and unusable matches. Persist full variant identity. Keep retail/net/wholesale, dated FX and tax treatment explicit before using any result for a country benchmark. Exercise ambiguous localized numbers, two-price sale pages and cross-border offers.
5. Connect eligible references to country-specific Hankook medians, Home and exports. Show client override and sourced value separately. Acceptance test one real source through both dashboard and reopened workbook, including non-USD comparison and missing-data paths.
6. Run resumable, quota-limited jobs independently of the browser. Add coverage per product/market/brand, measured precision and recall on labelled fixtures, and alerts for provider failures or anomalous zero-result runs. Schedule wider collection only after the pilot has a measured yield.

## Repair verification, 1 December 2026

The three strict expected failures above now pass as ordinary regression tests. The extractor handles HTML table rows, Product/Offer JSON (including JSON-LD scripts), and the explicit brand/size/rating/currency-amount vertical text layout. It also accepts an explicitly labelled fitted unit price when a retailer publishes two unit amounts and the four-tyre total independently confirms the first amount.

The UAE pilot persisted a Hankook Kinergy Eco2 K435, 205/55R16 91V, fitted price of AED 404.04 from PitStopArabia. The listed four-tyre total was AED 1,616.16. A live query of the dashboard pricing function returned the fitted reference for the UAE, and reopening the Excel export confirmed the matching Market prices row. Fitted prices remain separate from FOB, freight and margin. Country-specific comparisons use the chosen market; differing currencies never enter the same margin subtraction.

Migration 0004 expands observation identity to include load, speed, variant and price basis. The monthly cache version changed with the extraction rules. A provider connection closing mid-response now produces a retryable error. A durable job records each completed country/brand pair and can resume after a worker restart. A study progresses after closing the browser.

Verification suite: 50 passed, zero expected failures. The historical figures above refer to the earlier build. The tests cover previously failing fixtures, the corroborated fitted price, different variants at the same amount on the same page, source deduplication, provider interruption, country selection, client override, currency integrity, Excel/PPTX exports and durable study progress. Search-provider raw content is still required. A PDF lacking a currency or clear cell association, an empty JavaScript shell, or a mismatched specification cannot support a verified quote through this path. The discovery budget of one query per country/brand is a sample of suppliers; it does not exhaust all product sizes or listings.
