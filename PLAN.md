# Export Intelligence Plan

This repository implements the single-user tyre Export Management and Market Intelligence Platform described in the product brief. The source of truth is the attached build brief; key rules are captured here for the repository:

- Python 3.12 / FastAPI backend, Next.js App Router frontend, PostgreSQL, Docker Compose.
- Prices, customs rates, freight, costs and margins must come from sourced records or explicit calculations. AI may interpret and explain only.
- Countries, brands, model IDs and operational limits are configuration, not hardcoded market data.
- Build in phases: foundation, data, finance, market research, benchmarks, customs, orders, reporting and automation.
- Keep calculations in plain Python, trace financial outputs to inputs, and preserve approved plan versions.

Initial implementation establishes the containerized app, health endpoint, configuration, core tyre normalization and financial calculations. Subsequent phases extend this foundation.
