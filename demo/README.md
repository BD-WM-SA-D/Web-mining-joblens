# JobLens on the Tinix archive

Run `demo\start.cmd` on Windows with Python 3.13 and the Windows Python launcher. From the repository root, you can also run:

```powershell
py -3.13 -m venv .venv-pho
.\.venv-pho\Scripts\python.exe -m pip install -r demo/requirements.txt
.\.venv-pho\Scripts\python.exe -m demo
```

Open [localhost:8765](http://localhost:8765). Stop with Ctrl+C. Use `--port 8766` if needed. Slide 4 links to port 8765.

The first launch downloads a pinned [Tinix snapshot](https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions/tree/679c3a17347ff6ce769d9bf510c122a087493cf6) (293 MB), checks SHA-256, and builds a local index. Allow several minutes and 7 GB of free space. Wait for the server startup message. Subsequent launches work offline. If the download fails, place the same snapshot at `data/tinix/data.parquet`. To rebuild after dictionary or rule changes, stop the server and run `.\.venv-pho\Scripts\python.exe -m demo.jobs`. Data stays under the Git-ignored `data/tinix/` directory.

## Model selection

1. An explicit `JOBLENS_MINING_SKILL_MODEL` path takes priority. Supply a local WM2 token-classification directory with config, tokenizer, and trained weights in O / B-SKILL / I-SKILL order. For example, set `$env:JOBLENS_MINING_SKILL_MODEL = 'D:\models\wm2'` and run `.\demo\start.cmd`.
2. Otherwise the launcher uses `data/models/skill-extractor/` if present.
3. By default it combines a frozen [PhoBERT SimCSE encoder](https://huggingface.co/VoVanPhuc/sup-SimCSE-VietNamese-phobert-base/tree/608779b86741a8acd8c8d38132974ff04086b138) (542 MB, SHA-256 verified) with the bundled `skill-head.safetensors`. The resulting local model is cached at `data/models/demo-phobert`. The first model load may warn about a newly initialized classifier before the saved head is loaded. The service never silently switches to a dictionary if model loading fails.

The demo head was trained with seed 7 on 960 excerpts sampled from 2022–2024 Tinix postings with dictionary hits and 515 template examples. Labels come from aliases and WM2 rules. Reproduce via `python -m demo.train` in the activated environment. This is a separate model with no held-out quality estimate. Do not attribute the offline TopCV results to it.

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
  U[Profile text] --> H[PhoBERT BIO and alias extraction]
  F --> T[SQLite FTS5]
  H -->|New phrases| T
  T --> I[Shared skills and coverage]
  H -->|Canonical IDs| I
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

The archive contains 451,940 records after cleaning 606,878 raw rows. The builder streams Parquet batches and mirrors the ordering and thresholds in `tinix.clean`. Only 169,574 jobs have dictionary skills. FTS5 also indexes all 451,940 postings. Model-only phrases can retrieve jobs without dictionary hits. This is exact token phrase retrieval over titles, duties and requirements. The system does not run neural inference over the whole archive. The [health endpoint](http://localhost:8765/health) reports both counts. These are historical records from 2022–2026, not verified current vacancies.

## Live walkthrough

Select the Vietnamese software testing example. Open **Inspect skill sources** and compare **Skill IDs only** (526) with **PhoBERT + dictionary** (2,749). The latter includes 476 jobs with no dictionary hits. These counts are specific to one example with the packaged head. They measure retrieval volume, not accuracy. Use the year filter, then open a posting and click **Run PhoBERT on this posting**. This separate analysis does not change its score.

With the server running on port 8765, run `.\.venv-pho\Scripts\python.exe -m demo.check` to verify the archive counts and slide 4 against the local endpoints.

1. Select Canva and CapCut. Inspect the match count and the top result.
2. Toggle **Equipment** and open **Compare rankings**. Tinix #10433 moves from 8 to 1 because its benefits mention a laptop. The original positions include every match, even those outside the first 50.
3. Open **Why this match?** and expand **Original posting**. Verify the year, Tinix ID, source text, matched skills and benefit evidence. Save a job and reload the page.
4. Turn Equipment off to recover the original ranking. Try “Tôi dùng Python, SQL và Excel”.

For m shared skills among n identified job skills, the raw score is `m + 0.1 × m/n`. Divide by the highest raw score and add `0.30 × fraction of requested benefits found` using `service.preference.rerank`. Equal scores use descending year then ascending string ID. Ranking scores are not probabilities. The denominator includes dictionary skill IDs and additional matched query phrases. The demo uses PhoBERT, aliases and benefit rules. Sector-aware TF-IDF and review sentiment are separate experiments.

Only saved IDs persist in the browser. No sign-in, cloud inference or external API keys are required. Local assets include Inter and Lucide with licenses in static/. The telescope is an AI-generated illustration.

Source: Tinix AI, Vietnamese Job Descriptions, Le et al., CareerPathKG, EACL 2026 Industry Track. [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Non-commercial educational use. Records are normalized, deduplicated and masked, with derived skill and benefit annotations.
