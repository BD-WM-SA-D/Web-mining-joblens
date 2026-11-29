"""Test hợp đồng mining-service: mọi response khớp schema trong service/contract/mining.v1.yaml."""

import time
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

import service.app as svc
from service.index import build
from service.skills import SkillCatalog, slug

CONTRACT = yaml.safe_load((Path(__file__).parents[1] / "service/contract/mining.v1.yaml").read_text(encoding="utf-8"))


def check(name: str, body: dict) -> None:
    schema = {"$ref": f"#/components/schemas/{name}", "components": CONTRACT["components"]}
    Draft202012Validator(schema).validate(body)


@pytest.fixture
def client(monkeypatch):
    cat = SkillCatalog()
    rows = [
        {"job_uid": "a" * 40, "title": "Python Developer", "description": "Python, Django, SQL", "skill_tags": []},
        {"job_uid": "b" * 40, "title": "Tester", "description": "Viết test case", "skill_tags": ["SQL"]},
        {"job_uid": "c" * 40, "title": "Kế toán", "description": "Lập báo cáo thuế", "skill_tags": []},
    ]
    monkeypatch.setattr(svc, "job_index", {k: set(v) for k, v in build(rows, cat).items()})
    monkeypatch.setattr(svc, "index_snapshot", "fixture")
    return TestClient(svc.app)


def test_slug():
    assert slug("C++") == "cplusplus"
    assert slug("Thiết kế đồ họa") == "thiet-ke-do-hoa"


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    check("Health", r.json())


def test_extract_matches_contract_and_offsets(client):
    text = "Yêu cầu: thành thạo Python và SQL, biết Docker."
    body = client.post("/v1/skills:extract", json={"text": text}).json()
    check("ExtractResponse", body)
    forms = [s["surface_form"] for s in body["skills"]]
    assert {"Python", "SQL", "Docker"} <= set(forms)
    for s in body["skills"]:
        assert text[s["start"] : s["end"]] == s["surface_form"]
        assert s["skill_id"].startswith(("joblens:", "http"))


def test_extract_min_confidence_filters(client):
    body = client.post("/v1/skills:extract", json={"text": "Python", "min_confidence": 0.95}).json()
    assert body["skills"] == []


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/v1/skills:extract", {"text": ""}),
        ("/v1/skills:extract", {"text": "x" * 20001}),
        ("/v1/skills:extract", {"text": "Python", "extra": 1}),
        ("/v1/recommend", {"skill_ids": []}),
        ("/v1/recommend", {"skill_ids": ["x"], "k": 0}),
        ("/v1/recommend", {"skill_ids": ["x"], "preferred_benefits": ["khong_co_nhom_nay"]}),
        ("/v1/recommend", {"skill_ids": ["x"], "preferred_benefits": ["thiet_bi", "thiet_bi"]}),
        (
            "/v1/recommend",
            {
                "skill_ids": ["x"],
                "preferred_benefits": ["luong", "thuong", "bao_hiem", "dao_tao", "phu_cap", "thiet_bi"],
            },
        ),
    ],
)
def test_bad_request_is_400(client, path, payload):
    r = client.post(path, json=payload)
    assert r.status_code == 400
    check("Error", r.json())
    assert "x" * 50 not in r.json()["error"]  # không lặp lại văn bản đầu vào


def test_malformed_json_is_400(client):
    r = client.post("/v1/skills:extract", content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400
    check("Error", r.json())


def test_recommend_ranks_by_overlap(client):
    ids = sorted(SkillCatalog().skill_ids("Python SQL"))
    body = client.post("/v1/recommend", json={"skill_ids": ids, "k": 5}).json()
    check("RecommendResponse", body)
    uids = [i["job_uid"] for i in body["items"]]
    assert uids[0] == "a" * 40 and "c" * 40 not in uids


def test_recommend_with_preferences(client, monkeypatch):
    """Tin có đãi ngộ mong muốn được cộng điểm và trả câu bằng chứng; tin không hợp kỹ năng vẫn không lên."""
    monkeypatch.setattr(svc, "job_benefits", {"b" * 40: {"can_bang_cuoc_song": "Làm việc hybrid 2 ngày mỗi tuần"}})
    ids = sorted(SkillCatalog().skill_ids("Python SQL"))
    plain = client.post("/v1/recommend", json={"skill_ids": ids}).json()
    assert [i["job_uid"] for i in plain["items"]] == ["a" * 40, "b" * 40]
    assert all("matched_benefits" not in i for i in plain["items"])  # không gửi nguyện vọng thì như 0.1.0
    body = client.post("/v1/recommend", json={"skill_ids": ids, "preferred_benefits": ["can_bang_cuoc_song"]}).json()
    check("RecommendResponse", body)
    by_uid = {i["job_uid"]: i for i in body["items"]}
    a, b = by_uid["a" * 40], by_uid["b" * 40]
    assert b["score"] > {i["job_uid"]: i for i in plain["items"]}["b" * 40]["score"] / plain["items"][0]["score"]
    assert b["matched_benefits"] == [
        {"benefit_group": "can_bang_cuoc_song", "evidence": "Làm việc hybrid 2 ngày mỗi tuần"}
    ]
    assert a["matched_benefits"] == []
    assert "c" * 40 not in {i["job_uid"] for i in body["items"]}  # không hợp kỹ năng thì không lên nhờ đãi ngộ


def test_index_first_evidence():
    from service.index import first_evidence

    rows = [
        {"job_uid": "u", "benefit_group": "thuong", "field": "benefits", "sentence_index": 4, "sentence_text": "sau"},
        {"job_uid": "u", "benefit_group": "thuong", "field": "benefits", "sentence_index": 1, "sentence_text": "trước"},
        {
            "job_uid": "u",
            "benefit_group": "thuong",
            "field": "description",
            "sentence_index": 0,
            "sentence_text": "mô tả",
        },
    ]
    assert first_evidence(rows) == {"u": {"thuong": "trước"}}


def test_latency_under_3s(client):
    text = "Kinh nghiệm Java, Spring Boot, MySQL, Docker, Kubernetes. " * 300
    t = time.perf_counter()
    client.post("/v1/skills:extract", json={"text": text[:20000]})
    assert time.perf_counter() - t < 3


class _FakeModel:
    """Thay PhoBERT: trả span ký tự cố định, để test luồng chế độ mô hình mà không cần torch."""

    def spans(self, texts):
        text = texts[0]
        out = []
        for word in ("Python", "vận hành máy CNC"):
            i = text.find(word)
            if i >= 0:
                out.append((i, i + len(word)))
        return [out]


def test_extract_model_mode_matches_contract(client, monkeypatch):
    monkeypatch.setattr(svc, "skill_model", _FakeModel())
    monkeypatch.setattr(svc, "MODEL_VERSION", "skill-extractor:test")
    text = "Biết Python và vận hành máy CNC"
    body = client.post("/v1/skills:extract", json={"text": text}).json()
    check("ExtractResponse", body)
    assert body["model_version"] == "skill-extractor:test"
    got = {s["surface_form"]: s for s in body["skills"]}
    assert set(got) == {"Python", "vận hành máy CNC"}
    for s in body["skills"]:
        assert text[s["start"] : s["end"]] == s["surface_form"]
        assert s["confidence"] == 0.8
    assert got["vận hành máy CNC"]["skill_id"].startswith("joblens:")  # không có trong từ điển


def test_extract_model_mode_min_confidence(client, monkeypatch):
    monkeypatch.setattr(svc, "skill_model", _FakeModel())
    body = client.post("/v1/skills:extract", json={"text": "Python", "min_confidence": 0.85}).json()
    assert body["skills"] == []
