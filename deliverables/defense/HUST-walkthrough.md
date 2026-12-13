# JobLens · Slides 3–5

## 3. Why do two arrows converge on FastAPI?

Read the top row first. Before anyone searches, we remove duplicate and very short postings and mask contact details. The archive has two jobs. It must tell us which postings contain a skill, and it must tell us what an employer actually wrote about benefits.

Now follow Linh along the bottom row. PhoBERT tags her text and a dictionary resolves familiar terms to skill IDs. FastAPI looks up Canva and CapCut in the inverted index. The upper arrow supplies the job index. The lower arrow supplies the two skill IDs to look up. They meet when FastAPI reads the index. For skills outside the dictionary, we can search the original phrase in the SQLite FTS5 index.

For a job with m matching terms and n indexed skill IDs plus any matched extra phrases, S = m + 0.10 × m/n. Use the maximum S over all candidates in this search. The final score is S/max(S) + 0.30 × b. Here b is the fraction of requested benefits found and defaults to zero when none are requested. The weight is a heuristic. Rank before selecting the first 50 results.

Follow the arrow to the right. The ranker uses benefit evidence attached to the retrieved job IDs. The preference affects the order of the candidates. A laptop cannot bring an unrelated job into the pool. Neither arrow represents training during a request.

## 4. Why does a job move from first to 241st?

Select the Canva and CapCut example. There are 3,895 Canva matches and 3,024 CapCut matches. Exactly 1,530 IDs occur in both sets. Subtract those once, leaving 5,389 unique jobs. A job matching both skills gets credit for two matches but appears once.

Both example jobs have two recognized skills and match both. Their score is 2 + 0.1 × 2/2 = 2.10. Dividing by the best raw score makes both 1.00. Ties use newest year first and then ascending source ID as text.

Turn on Equipment. Tinix #10433 mentions a laptop and gains 0.30, reaching 1.30. Tinix #10131 stays at 1.00. The internship drops to rank 241 because 240 jobs matching both tools also mention equipment. Open Why this match? to inspect the source text. A mention is evidence of advertising, not a guarantee.

## 5. Did the model become more accurate?

Select the third example with all years. Inspect skill sources. Software testing maps to an ID. System design is an extra phrase. Switch between Skill IDs only and PhoBERT + dictionary.

The model stays fixed. The retrieval policy changes. The pool increases from 526 to 2,749. Of the 2,223 extra matches, 476 have no dictionary IDs at all. The rest have IDs for other skills. Additional matches require human relevance judgments.

## Separate the live demonstration from the original model study

The demo checkpoint is identified in the slide 5 notes. Run `python -m demo.check` with the local server running to compare its SHA-256 with the deck and verify both examples.

Slides 8–10 describe the [archived TopCV experiments](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/ff8d2c452cab663145041d2ad4dd72cd897deb28/experiments/results.md). The original [seed 1 test run](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/ff8d2c452cab663145041d2ad4dd72cd897deb28/experiments/runs/2026-11-19-wm2-phobert-weak-llm-test-s1.json) scored 0.7285 strict span F1. The three-seed mean was 0.7297. The demo loads one WM2 checkpoint from demo-models/skill-extractor. The three-seed mean measures span extraction on TopCV, not the quality of the ranked shortlist.
