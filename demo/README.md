# JobLens · Local product demo

Run from the repository root on Windows with Python 3.12 or later. Double-click `demo/start.cmd` or run the following commands.

```powershell
python -m venv .venv-demo
.\.venv-demo\Scripts\python.exe -m pip install -r demo/requirements.txt
.\.venv-demo\Scripts\python.exe -m demo
```

Open http://localhost:8765. Ctrl+C stops the server. If needed, pass `--port 8766` to the final command. After installation the app works offline.

## Live walkthrough (45 seconds)

1. Click the Canva and CapCut example. Marketing Assistant leads because both of its listed skills match.
2. Choose **Training**. Content Creator moves to first place. The posting offers a paid SEO course.
3. Open **Compare rankings**. Only the benefit preference changed. The second role's normalized score went from 0.98 to 1.28.
4. Click **Why this match?** to see the skill gap, evidence and score breakdown. Bookmark the job and open **Saved jobs**.
5. Turn Training off to reproduce the first ranking. Try a different profile, for example “Tôi thường dùng Python, SQL và Excel”.

## Scope

The demo starts a separate loopback-only instance of the repository's FastAPI app. It loads 18 fictional vacancies into memory with manually curated skill and benefit annotations. It never writes to the production index. Text extraction uses the existing dictionary endpoint with a small client-side fallback for short skill names such as SEO. The recommendation endpoint and benefit reranker are the project implementation. With no preferences the UI normalizes the raw score by the best result for comparability. Scores are not probabilities. The app does not run the offline TF-IDF benchmark or PhoBERT.

Only bookmarks persist in local storage. No CV files, sign-in, API keys or third-party network calls are needed. Includes locally bundled Inter and Lucide assets with licenses in static/. The telescope is an AI-generated illustration.

Design references: [Frontend Design](https://github.com/anthropics/skills/tree/main/skills/frontend-design), [Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines), [Nielsen Norman Group usability heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/).
