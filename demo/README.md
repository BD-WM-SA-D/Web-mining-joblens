# JobLens on the Tinix archive

Run `demo\start.cmd` on Windows with Python 3.12 or newer. From the repository root, you can also run:

```powershell
python -m venv .venv-demo
.\.venv-demo\Scripts\python.exe -m pip install -r demo/requirements.txt
.\.venv-demo\Scripts\python.exe -m demo
```

Open [localhost:8765](http://localhost:8765). Stop with Ctrl+C. Use `--port 8766` if needed. Slide 4 links to port 8765.

The first launch downloads a pinned [Tinix snapshot](https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions/tree/679c3a17347ff6ce769d9bf510c122a087493cf6) (293 MB), checks SHA-256, and builds a local index. Allow several minutes and 3 GB of free space. Wait for the server startup message. Subsequent launches work offline. If the download fails, place the same snapshot at `data/tinix/data.parquet`. To rebuild after dictionary or rule changes, stop the server and run `.\.venv-demo\Scripts\python.exe -m demo.jobs`. Data stays under the Git-ignored `data/tinix/` directory.

## Architecture

```mermaid
flowchart LR
  A[Tinix Parquet] --> B[Normalize and deduplicate]
  B --> C[Mask contacts]
  C --> D[Dictionary skill IDs]
  C --> E[Benefit rules and evidence]
  D --> F[(SQLite archive)]
  E --> F
  F -->|startup| G[Inverted skill index]
  U[Profile text] --> H[FastAPI dictionary extraction]
  H --> I[Shared skills and coverage]
  G --> I
  I --> J[Normalize and rerank]
  P[Preferences] --> J
  J --> K[Top 50 IDs]
  K --> L[Fetch posting text and evidence]
  F --> L
  L --> M[Browser shortlist]
  C -. research .-> N[Industry and skill trends]
  C -. research .-> O[TF-IDF retrieval benchmark]
  V[VietJobs and TopCV] --> Q[PhoBERT span evaluation]
  R[Company reviews] --> S[Aspect sentiment]
```

The archive contains 451,940 records after cleaning 606,878 raw rows. The builder streams Parquet batches and mirrors the ordering and thresholds in `tinix.clean`. Only 169,574 jobs have dictionary skills. A posting with zero recognized skills cannot pass a shared-skill filter. The [health endpoint](http://localhost:8765/health) reports both counts. These are historical records from 2022–2026, not verified current vacancies.

## Live walkthrough

With the server running on port 8765, run `.\.venv-demo\Scripts\python.exe -m demo.check` to verify the archive counts and slide 4 against the local endpoints.

1. Select Canva and CapCut. Inspect the match count and the top result.
2. Toggle **Equipment** and open **Compare rankings**. Tinix #10433 moves from 8 to 1 because its benefits mention a laptop. The original positions include every match, even those outside the first 50.
3. Open **Why this match?** and expand **Original posting**. Verify the year, Tinix ID, source text, matched skills and benefit evidence. Save a job and reload the page.
4. Turn Equipment off to recover the original ranking. Try “Tôi dùng Python, SQL và Excel”.

For m shared skills among n identified job skills, the raw score is `m + 0.1 × m/n`. Divide by the highest raw score and add `0.30 × fraction of requested benefits found` using `service.preference.rerank`. Equal scores use descending year then ascending string ID. Ranking scores are not probabilities. The demo uses dictionary extraction and benefit rules. PhoBERT, sector-aware TF-IDF and review sentiment are separate experiments.

Only saved IDs persist in the browser. No sign-in, cloud inference or external API keys are required. Local assets include Inter and Lucide with licenses in static/. The telescope is an AI-generated illustration.

Source: Tinix AI, Vietnamese Job Descriptions, Le et al., CareerPathKG, EACL 2026 Industry Track. [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Non-commercial educational use. Records are normalized, deduplicated and masked, with derived skill and benefit annotations.
