# JobLens on the Tinix archive

Run `demo\start.cmd` on Windows with Python 3.13 and the Windows Python launcher. From the repository root, you can also run:

```powershell
py -3.13 -m venv .venv-pho
.\.venv-pho\Scripts\python.exe -m pip install -r demo/requirements.txt
.\.venv-pho\Scripts\python.exe -m demo
```

Open [localhost:8765](http://localhost:8765). Stop with Ctrl+C. Use `--port 8766` if needed. Slide 4 links to port 8765.

Run `git lfs pull` to download the checkpoint before starting. The first launch downloads a pinned [Tinix snapshot](https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions/tree/679c3a17347ff6ce769d9bf510c122a087493cf6) (293 MB), checks SHA-256, and builds a local index. Allow several minutes and 7 GB of free space. Wait for the server startup message. Subsequent launches work offline. If the download fails, place the same snapshot at `data/tinix/data.parquet`. To rebuild after dictionary or rule changes, stop the server and run `.\.venv-pho\Scripts\python.exe -m demo.jobs`. Data stays under the Git-ignored `data/tinix/` directory.

## Model selection

The default checkpoint is [the team's WM2 skill extractor](../demo-models/README.md), a PhoBERT BIO tagger. Run `git lfs pull` after cloning. The service stops with an error if weights are missing. You can set `JOBLENS_MINING_SKILL_MODEL` to another compatible local directory for experiments. The deck check detects a change of weights.

Slide 8 reports the mean over three TopCV training seeds. The demo loads one checkpoint and supplements the tagger with dictionary matches and full-text retrieval. No training is required.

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

Select the Vietnamese software testing example. Open **Inspect skill sources** and compare **Skill IDs only** (526) with **PhoBERT + dictionary** (2,749). The latter includes 476 jobs with no dictionary hits. These counts are specific to one example with the WM2 checkpoint. They measure retrieval volume, not accuracy. Use the year filter, then open a posting and click **Run PhoBERT on this posting**. This separate analysis does not change its score.

With the server running on port 8765, run `.\.venv-pho\Scripts\python.exe -m demo.check` to verify the archive counts and slide 4 against the local endpoints.

1. Select Canva and CapCut. Inspect the match count and the top result.
2. Toggle **Equipment** and open **Compare rankings**. Tinix #10433 moves from 8 to 1 because its benefits mention a laptop. The original positions include every match, even those outside the first 50.
3. Open **Why this match?** and expand **Original posting**. Verify the year, Tinix ID, source text, matched skills and benefit evidence. Save a job and reload the page.
4. Turn Equipment off to recover the original ranking. Try “Tôi dùng Python, SQL và Excel”.

For m shared skills among n identified job skills, the raw score is `m + 0.1 × m/n`. Divide by the highest raw score and add `0.30 × fraction of requested benefits found` using `service.preference.rerank`. Equal scores use descending year then ascending string ID. Ranking scores are not probabilities. The denominator includes dictionary skill IDs and additional matched query phrases. The demo uses PhoBERT, aliases and benefit rules. Sector-aware TF-IDF and review sentiment are separate experiments.

Only saved IDs persist in the browser. No sign-in, cloud inference or external API keys are required. Local assets include Inter and Lucide with licenses in static/. The telescope is an AI-generated illustration.

Source: Tinix AI, Vietnamese Job Descriptions, Le et al., CareerPathKG, EACL 2026 Industry Track. [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Non-commercial educational use. Records are normalized, deduplicated and masked, with derived skill and benefit annotations.

## Full-archive WM2 job index

With a CUDA-enabled PyTorch build, the census prints the GPU name at startup. It sorts sentences by encoded length and batches up to 768 padded tokens or 128 sentences at a time. This is independent of the 64-job transaction size. In PowerShell, set `$env:JOBLENS_BATCH_TOKENS="512"` before starting to reduce memory use, or use `"0"` for the original 32-sentence batches. On CUDA allocation failure, inference retries a smaller batch down to one sentence. CPU runs keep the original batching by default.

After the initial Tinix setup, run the following in a second terminal from the repository root. Allow the machine to stay awake. The CPU run can take several days. Use one writer only.

```powershell
.\.venv-pho\Scripts\python.exe -u -m demo.census
.\.venv-pho\Scripts\python.exe -m demo.finish
```

The job shuffles sorted IDs with seed 4868, examines the title, duties and requirements using the project's WM2 sentence filters, and commits every 64 jobs. Repeating the command resumes from the last committed batch. Identical sentences share cached predictions. SQLite stores new term-to-job posting lists in `data/tinix/wm2.sqlite`. Keep the original archive, tokenizer and checkpoint fixed. Do not replace the data or run two writers during the build.

Click **Job coverage** in the footer or open [/coverage](http://localhost:8765/coverage). Both extractors use the same processed IDs. The fixed first 512 records reproduce the pilot on slide 6. Choose **PhoBERT job index** in the results to search neural postings only. Reload the page if indexing began after you opened it. During the rebuild, this option sees only committed postings. Default search and the other two modes retain their full pools. The default score denominator counts indexed IDs plus extra query phrases. WM2 mode uses all distinct extracted terms on the job.

A separate process can run `python -m demo.finish --wait` in the activated environment. After the index passes integrity and count checks, it writes `deliverables/slides/JobLens-HUST-full.pptx` and `deliverables/defense/wm2-full.json` locally. The full deck replaces slide 6 in a copy and preserves the original pilot deck. No automatic publication to GitHub.

## Evidence behind the architecture

- [Design choices, limitations and defense questions in Vietnamese](../deliverables/defense/architecture-vi.md).
- Run `python -m demo.intervals` to reproduce 95% intervals using the committed [paired pilot](../deliverables/defense/wm2-pilot.json) and [timing and rank results](../deliverables/defense/architecture-ablation.json).
- Run `python -m demo.benchmark` to measure your own machine. Timings vary. This writes a separate local JSON under data/tinix and does not replace the published run.
