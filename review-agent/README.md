# Review Agent – Phase 1 prototype

An AI agent that reviews vendor document submissions (GTP, GA drawings, schematics, BOM, rating plate…)
and drafts the Comment Resolution Sheet (CRS) for the owner's engineer to approve.

Phase 1 covers **HV SF6 circuit breakers** and checks:

| Check | Example from the sample 245 kV CB submission |
|---|---|
| **Consistency inside the submission**: same parameter, different values on different pages | Rated current 2500 A (GTP, rating plate) vs "upto 4000 A" (GA note); closing time ≤ 70 ms vs ≤ 100 ms; motor 240 V vs 230 V |
| **Units**: wrong or unclear units | Wind load given as "260/80 kg/cm2/m/sec" |
| **Required values not stated** | Galvanising thickness, terminal loads, three-phase reclosing dead time ("Not Applicable") |
| **Missing documents** | QAP, routine test reports, support structure drawing |
| **Design basis / customer spec** (if uploaded) | Closing time must be < 75 ms → GA's ≤ 100 ms deviates |
| **Engineering observations** (AI judgement, advisory) | Mechanism 1781 mm above plinth, reached by ladder |

## Architecture

```
React (Vite, Tailwind)  ──►  Node / Express / Prisma  ──►  PostgreSQL
        :8080                     :4000                (reviews, facts, CRS comments)
                                    │
                                    ▼
                         Python FastAPI AI service  ──►  Gemini API
                                  :8000
```

The AI service runs the review pipeline:

1. **Read pages**: every page is rendered as an image (drawings have no usable text); A3 drawings are also
   sent as two zoomed halves so small notes stay readable.
2. **Extract facts**: Gemini reads each page and returns structured values using the canonical
   parameter keys in `ai-service/app/catalog/circuit_breaker.yaml`, with the page number and a quote.
3. **Check in Python**: units are normalised and every comparison is done in code, not by the LLM
   (`checks.py`). Numbers are never compared by the model.
4. **Write CRS**: Gemini merges related findings into owner's-engineer style comments
   ("[IN] [Mandatory] … Required: …") and suggests a review code (A–E). A safety net guarantees that
   no mandatory finding is dropped or downgraded by the writer, and that the code matches the comments.
   If some pages could not be read, the review is marked **INCOMPLETE** and "not submitted" / "not stated"
   findings are listed as warnings instead of comments; if no page could be read, the review fails.
5. **Reviewer**: in the UI the engineer accepts / rejects / edits each comment, adds their own, sets
   the final code and downloads the CRS as Excel.

## Run it

Requirements: Docker Desktop (or Docker Engine + Compose) and a Gemini API key.

```powershell
Copy-Item .env.example .env # set GEMINI_API_KEY in .env
docker compose up --build
```

The free tier has usage limits, and Google may use free-tier prompts and responses to improve its products.
Do not submit confidential vendor documents unless that data use is approved.

Open http://localhost:8080 → **New review** → upload the vendor PDF (and optionally the design basis) → wait a few
minutes → review the comments → **Download CRS (Excel)**.

The green dot top-right shows whether the database and AI service are reachable and the API key is set.

### Development without Docker

```bash
# Postgres running locally, then:
cd ai-service && pip install -r requirements.txt && DATA_DIR=../data uvicorn app.main:app --port 8000
cd backend   && npm install && DATABASE_URL=postgresql://... DATA_DIR=../data AI_SERVICE_URL=http://localhost:8000 \
                npx prisma db push && npm run dev
cd frontend  && npm install && npm run dev      # http://localhost:5173 (proxies /api to :4000)
```

`DATA_DIR` must be the **same folder** for backend and AI service (uploads and page images are shared through it).

### Tests

```bash
cd ai-service && python -m pytest -q
```

The tests run the full pipeline on the sample submission in `tests/sample/` with a fake model that returns
what the model is expected to read from those pages. They check that the checks catch the same issues as the
human reviewer's CRS (Sl. No. 2, 3, 5, 7, 10, 17) and do **not** flag values that are only written
differently (e.g. `O-0.3s-CO-3min-CO` vs `0-0.3 SEC-CO-3 MIN-CO`, `1050 kV (peak)` vs `1050 Kvp`).

## Tuning the review (no code)

Edit `ai-service/app/catalog/circuit_breaker.yaml`:

- `parameters`: the values the agent extracts and compares. Add a parameter here and it is extracted and
  cross-checked automatically.
- `required_documents`: what a complete submission must contain, with MANDATORY / ADVISORY.
- `required_parameters`: values that must be stated explicitly in the GTP.

**New equipment type**: copy the file to e.g. `power_transformer.yaml`, change `equipment_type`, `label`,
parameters and lists. It appears in the "Equipment type" dropdown after restarting the AI service.

## Settings (.env)

| Variable | Default | Notes |
|---|---|---|
| `GEMINI_API_KEY` | – | required; create in Google AI Studio |
| `GEMINI_MODEL` | `gemini-helium` | Gemini Developer API model ID |
| `GEMINI_CONCURRENCY` | 2 | pages read in parallel; lower it if you hit free-tier rate limits |
| `POSTGRES_PASSWORD` | review | change for any shared deployment |
| `APP_PORT` | 8080 | web UI port |

## Known limits of Phase 1

- Equipment catalog for circuit breakers only.
- Design basis is read per review (not yet stored as a reusable project rulebook).
- No standards library (IS / IEC / IEEE / CEA) yet: Phase 3.
- No precedent memory from past CRS yet: Phase 4. Reviewer edits are already stored in the database
  (`Finding.edited`, `status`, `reviewerNote`) so they can feed it later.
- Jobs are held in memory by the AI service; if it restarts mid-review, click **Re-run**.
- No user login; run it on an internal network only.

## Measuring quality

Upload old submissions that already have a human CRS. If the PDF still contains the reviewer's markups, the
**Existing markups** tab lists them next to the agent's comments so you can see what it caught and missed.
Do this on 20–30 past documents before relying on it for live reviews.
