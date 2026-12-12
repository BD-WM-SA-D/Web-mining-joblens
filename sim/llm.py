"""Bước 4–5: LLM viết phần chữ cho từng khung, rồi một lượt LLM thứ hai rà soát chặt.

- Prompt viết bằng tiếng Anh, theo đặc tả. Không prompt nào nói tới mô phỏng hay hệ gợi ý (quy tắc 6).
- Chỉ gửi khung tổng hợp (không phải dữ liệu thật) và tên kỹ năng lấy từ tin Tinix (bộ dữ liệu công khai).
- Key đọc từ `.env` (OPENAI_API_KEY), không in ra. Mỗi lần gọi ghi token và chi phí ước; dừng khi vượt ngân sách.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

URL = "https://api.openai.com/v1/chat/completions"
# USD / 1 triệu token (vào, vào có cache, ra); chép từ ie/llm_label.py, chưa đối chiếu trang OpenAI.
PRICES = {
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-6.1-terra": (1.00, 0.05, 5.00),
    "gpt-6.1-sol": (2.00, 0.10, 10.00),
}
PROMPT_VERSION = "persona-0.1"

ENRICH_SYSTEM = """You will write the private background of ONE job seeker in Vietnam.
You are given a fixed skeleton sampled from labour statistics.

# SKELETON (immutable)
{skeleton_json}

# HARD RULES
1. Do NOT change, contradict, or improve any skeleton field.
2. Do NOT set or change salary_expectation. Use the given value and give a
   plausible reason for it (peer offers, old information, overrated own
   market value, or a recent job change).
3. Everything you add must be realistic for this exact skeleton in the
   Vietnamese labour market. If a detail would be unusual for the combination,
   leave it out.
4. Include at least two imperfections from: skill gap, vague career goal,
   CV gap, inconsistent search habits, limited knowledge of the target
   industry, misaligned expectation.
5. Do NOT make the person polished, ambitious, or highly skilled by default.
   Skill levels must fit education and experience.
6. Use skill names from ESCO or O*NET where possible. When the same skill
   appears in the list of names used in Vietnamese job ads below, write it the
   way the list writes it.

# LANGUAGE
Write target_roles, deal_breakers, reason_for_salary_expectation, short_bio and
imperfection details in Vietnamese, the way this person would write them.
target_roles are job titles as they appear in Vietnamese job ads.

# SKILL NAMES USED IN VIETNAMESE JOB ADS FOR THIS INDUSTRY
{skill_hint}

OUTPUT: valid JSON only, matching the given schema. short_bio has at most
3 sentences, plain voice, no marketing language."""

REVIEW_SYSTEM = """You are a strict reviewer of job-seeker profiles for the Vietnamese labour market.
You get one full record: a fixed skeleton and a written background.

Check the full record:
1. Does any detail contradict the skeleton?
2. Is the skill level plausible for education + experience?
3. Is the salary reason plausible, and is the value within 0.5x-2x the market median?
4. Is the person suspiciously ideal (too skilled, too decisive, too confident)?
5. Is any trait combination rare or incongruous?
6. Does the background contain at least two imperfections?

severity: "high" if the record contradicts the skeleton, is clearly implausible,
or breaks the salary range; "medium" for real but fixable doubts; "low" otherwise.
Return valid JSON only: {"valid": bool, "issues": ["..."], "severity": "low|medium|high"}"""

LEVEL = {"type": "integer", "enum": [1, 2, 3, 4, 5]}
IMPERFECTIONS = [
    "skill_gap", "vague_career_goal", "cv_gap", "inconsistent_search_habits",
    "limited_knowledge_of_target_industry", "misaligned_expectation",
]  # fmt: skip


def _obj(props: dict) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


ENRICH_SCHEMA = _obj(
    {
        "skills": {"type": "array", "items": _obj({"name": {"type": "string"}, "level": LEVEL})},
        "target_roles": {"type": "array", "items": {"type": "string"}},
        "deal_breakers": {"type": "array", "items": {"type": "string"}},
        "remote_preference": {"type": "string", "enum": ["onsite", "hybrid", "remote"]},
        "max_commute_km": {"type": "integer"},
        "personality": _obj({k: LEVEL for k in ("decisiveness", "risk_taking", "patience", "confidence")}),
        "application_behavior": _obj(
            {
                "apply_style": {"type": "string", "enum": ["selective", "spray_and_pray", "stretch_seeker"]},
                "applies_if_requirements_met_pct": {"type": "integer"},
            }
        ),
        "reason_for_salary_expectation": {"type": "string"},
        "short_bio": {"type": "string"},
        # thêm so với đặc tả: để code đếm được luật "ít nhất hai điểm chưa hoàn hảo"
        "imperfections": {
            "type": "array",
            "items": _obj({"type": {"type": "string", "enum": IMPERFECTIONS}, "detail": {"type": "string"}}),
        },
    }
)
REVIEW_SCHEMA = _obj(
    {
        "valid": {"type": "boolean"},
        "issues": {"type": "array", "items": {"type": "string"}},
        "severity": {"type": "string", "enum": ["low", "medium", "high"]},
    }
)


def read_key() -> str:
    """Ưu tiên key trong `.env` của repo (giống ie/llm_label.py), sau đó mới tới biến môi trường."""
    key = None
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("OPENAI_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"')
    key = key or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("Thiếu OPENAI_API_KEY (.env)")
    return key


class Budget:
    def __init__(self, model: str, usd: float, log_path):
        self.model, self.usd, self.spent, self.log_path = model, usd, 0.0, log_path
        self.lock = threading.Lock()

    def add(self, usage: dict, kind: str, pid: str) -> None:
        p_in, p_cache, p_out = PRICES[self.model]
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
        fresh = usage.get("prompt_tokens", 0) - cached
        usd = (fresh * p_in + cached * p_cache + usage.get("completion_tokens", 0) * p_out) / 1e6
        with self.lock:
            self.spent += usd
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.time(), "kind": kind, "id": pid, "usage": usage, "usd": usd}) + "\n")

    def exceeded(self) -> bool:
        return self.spent >= self.usd


class Client:
    def __init__(self, model: str, budget: Budget):
        self.key, self.model, self.budget = read_key(), model, budget
        self.temperature_ok = True

    def _post(self, body: dict) -> dict:
        req = urllib.request.Request(
            URL,
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
        )
        return json.load(urllib.request.urlopen(req, timeout=180))

    def chat(self, system: str, user: str, schema: dict, name: str, temperature: float, seed: int, kind: str, pid: str):
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}},
            "seed": seed,
        }
        if self.temperature_ok:
            body["temperature"] = temperature
        for attempt in range(4):
            try:
                data = self._post(body)
                break
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")
                if e.code == 400 and "temperature" in msg and "temperature" in body:
                    self.temperature_ok = False  # mô hình không nhận temperature: ghi lại, gọi lại không có nó
                    body.pop("temperature")
                    continue
                if e.code in (429, 500, 502, 503) and attempt < 3:
                    time.sleep(2**attempt * 5)
                    continue
                raise RuntimeError(f"HTTP {e.code}: {msg[:300]}") from e
            except (urllib.error.URLError, TimeoutError):
                if attempt < 3:
                    time.sleep(2**attempt * 5)
                    continue
                raise
        self.budget.add(data.get("usage", {}), kind, pid)
        return json.loads(data["choices"][0]["message"]["content"])


def enrich(client: Client, skeleton: dict, skill_hint: list[str], temperature: float, seed: int, pid: str) -> dict:
    system = ENRICH_SYSTEM.format(
        skeleton_json=json.dumps(skeleton, ensure_ascii=False, indent=1), skill_hint=", ".join(skill_hint)
    )
    return client.chat(system, "Write the background now.", ENRICH_SCHEMA, "persona", temperature, seed, "enrich", pid)


def review(client: Client, skeleton: dict, market_median_vnd: int, enrichment: dict, seed: int, pid: str) -> dict:
    record = {"skeleton": {**skeleton, "market_median_vnd": market_median_vnd}, "background": enrichment}
    user = json.dumps(record, ensure_ascii=False, indent=1)
    return client.chat(REVIEW_SYSTEM, user, REVIEW_SCHEMA, "review", 0.0, seed, "review", pid)


def code_checks(e: dict, skel: dict) -> tuple[list[str], list[str]]:
    """Kiểm bằng code sau khi LLM viết: (lỗi cứng → loại, lỗi mềm → ghi lại)."""
    hard, soft = [], []
    if not 3 <= len(e["skills"]) <= 15:
        hard.append(f"{len(e['skills'])} skills (allowed 3-15)")
    if not 0 <= e["max_commute_km"] <= 150:
        hard.append(f"max_commute_km={e['max_commute_km']}")
    pct = e["application_behavior"]["applies_if_requirements_met_pct"]
    if not 0 <= pct <= 100:
        hard.append(f"applies_if_requirements_met_pct={pct}")
    if len({i["type"] for i in e["imperfections"]}) < 2:
        hard.append("fewer than two distinct imperfections")
    if not e["target_roles"]:
        hard.append("no target role")
    if skel["years_experience"] <= 1 and any(s["level"] == 5 for s in e["skills"]):
        soft.append("level-5 skill with <= 1 year of experience")
    if sum(e["personality"].values()) >= 18:
        soft.append("personality scores near the top on every trait")
    return hard, soft
