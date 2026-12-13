"""Serve the demo on loopback in a dedicated process. No external services."""
import argparse
import os
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    # Keep demo data separate from any local research artifacts.
    os.environ.pop("JOBLENS_MINING_SKILL_MODEL", None)
    os.environ["JOBLENS_MINING_INDEX"] = str(ROOT / "unused-demo-index.json")
    from service import app as mining
    from demo.jobs import load_jobs

    jobs, labels = load_jobs(mining.catalog)
    mining.job_index = {j["id"]: set(j["skills"]) for j in jobs}
    mining.job_benefits = {j["id"]: j["benefits"] for j in jobs}
    mining.index_snapshot = "joblens-illustrative-v1"
    app = mining.app
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])

    @app.get("/demo-data")
    def demo_data():
        return {"jobs": jobs, "labels": labels}

    app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="demo")
    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
