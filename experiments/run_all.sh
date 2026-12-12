#!/usr/bin/env bash
# Chạy lại mọi số liệu chính thức trong experiments/results.md, một lượt: mô hình trích kỹ năng, luật đãi ngộ,
# ABSA, và toàn bộ phần phân tích trên Tinix (ngành, kỹ năng, đãi ngộ, gợi ý việc làm).
#
#     bash experiments/run_all.sh                 # log ở data/logs/run_all-<ngày giờ>/
#     ONLY='tinix_|wm2_dict' bash experiments/run_all.sh   # chỉ chạy các bước có tên khớp regex
#
# Không crawl, không gửi request ra ngoài. Cần: dữ liệu trong data/ (Tinix, snapshot, nhãn), GPU nếu phải train
# lại PhoBERT (bỏ qua nếu model đã có). Các bước chấm test chỉ tái lập số đã chốt: tham số đã cố định từ trước.
# Mỗi bước ghi một file log; bước lỗi không dừng cả lượt, cuối cùng in danh sách bước lỗi.
set -u
cd "$(dirname "$0")/.."
export PYTHONIOENCODING=utf-8
LOG="data/logs/run_all-$(date +%Y%m%d-%H%M)"
mkdir -p "$LOG"
FAILED=()

step() {  # step <tên> <lệnh…>
  local name=$1; shift
  [[ -n "${ONLY:-}" && ! "$name" =~ $ONLY ]] && return 0
  echo "== $name: $*" | tee -a "$LOG/_tong.txt"
  local t0=$SECONDS
  if "$@" >"$LOG/$name.txt" 2>&1; then
    echo "   ok ($((SECONDS - t0)) giây)" | tee -a "$LOG/_tong.txt"
  else
    echo "   LỖI ($((SECONDS - t0)) giây) – xem $LOG/$name.txt" | tee -a "$LOG/_tong.txt"
    FAILED+=("$name")
  fi
}
py() { uv run python -m "$@"; }

echo "commit: $(git rev-parse --short HEAD)$(git diff --quiet HEAD -- . ':!data' ':!experiments/runs' || echo -dirty)" | tee "$LOG/_tong.txt"

# WM2 – trích kỹ năng. Baseline: từ điển alias. Hệ chính: PhoBERT trên nhãn yếu, 3 seed;
# PhoBERT trên nhãn yếu từ tag giữ làm dòng so sánh (số cũ). Train lại chỉ khi thiếu model.
step wm2_dict_test     py ie.baseline_dict --bio data/annotation/skill_test1.bio.jsonl --eval-set skill_test1 --split test --snapshot topcv_20261012
for s in 1 2 3; do
  [ -f "data/models/wm2-phobert-tag-s$s/config.json" ] || step "wm2_train_s$s" py ie.phobert train --weak tag --seed "$s"
  step "wm2_phobert_test_s$s" py ie.phobert eval --model "data/models/wm2-phobert-tag-s$s" --bio data/annotation/skill_test1.bio.jsonl --eval-set skill_test1 --split test --seed "$s"
done
step wm2_paired        py experiments.paired_wm2 --bio data/annotation/skill_test1.bio.jsonl
for s in 1 2 3; do
  [ -f "data/models/wm2-phobert-selftrain-s$s/config.json" ] || step "wm2_selftrain_train_s$s" py ie.phobert train --weak selftrain --seed "$s"
  step "wm2_selftrain_test_s$s" py ie.phobert eval --weak selftrain --model "data/models/wm2-phobert-selftrain-s$s" --bio data/annotation/skill_test1.bio.jsonl --eval-set skill_test1 --split test --seed "$s"
done
step wm2_selftrain_paired     py experiments.paired_wm2 --bio data/annotation/skill_test1.bio.jsonl --prefix wm2-phobert-selftrain --out data/eval/skill_test1_preds_selftrain.json
step wm2_diag          py experiments.diag_wm2
step wm2_kappa         py annotation.kappa_skill

# Đãi ngộ – luật từ khóa so với PhoBERT phân loại đa nhãn, trên tập test câu tự gán.
step dai_ngo_rules     py ie.eval_dai_ngo --merged data/annotation/dai_ngo_main.merged.json --split data/annotation/dai_ngo_main.split.json --side test

# WM3 – ABSA. Baseline: từ điển; mốc phụ: luật một dòng theo `section`. So: mô hình lai (từ điển + TF-IDF + LR).
step wm3_cv            py absa.supervised cv --model all
step wm3_test          py absa.supervised test --model hybrid
step wm3_paired_dict   py experiments.paired_wm3
step wm3_paired_sect   py experiments.paired_wm3 --baseline section
step wm3_diag          py experiments.diag_wm3
step wm3_stars         py absa.company_eval --b 2000
step wm3_kappa         py annotation.kappa_absa --a data/annotation/absa_test1.absa.jsonl --b data/annotation/absa_kappa1_p2.absa.jsonl

# Tinix – làm sạch, phân loại ngành (nhãn yếu → mô hình → chấm trên tập người gán).
step tinix_clean          py tinix.clean
step tinix_ind_weak       py tinix.industry.weak_labels
step tinix_ind_clf        py tinix.industry.clf
step tinix_ind_ablation   py tinix.industry.ablation
step tinix_ind_devconfirm py tinix.industry.dev_confirm
step tinix_ind_test       py tinix.industry.score_test
step tinix_ind_predict    py tinix.industry.predict
step tinix_ind_kappa      py annotation.kappa_nganh

# Tinix – kỹ năng, đãi ngộ theo ngành và năm; gợi ý việc làm (đánh giá offline bằng nhãn đại diện).
step tinix_reco_queries   py tinix.reco queries
step tinix_skills_dict    py tinix.skills dict
[ -f data/tinix/skills_phobert_spans.parquet ] || step tinix_skills_phobert py tinix.skills phobert
step tinix_skills_tables  py tinix.skills tables
step tinix_skills_check   py tinix.skills score-check
step tinix_benefits       py tinix.benefits run
step tinix_benefits_check py tinix.benefits score-check
step tinix_reco_dev       py tinix.reco dev
step tinix_reco_test      py tinix.reco test
step tinix_reco_geo_dev   py tinix.reco geo-dev
step tinix_reco_geo_test  py tinix.reco geo-test

echo | tee -a "$LOG/_tong.txt"
if [ ${#FAILED[@]} -eq 0 ]; then echo "Xong, không bước nào lỗi. Log: $LOG" | tee -a "$LOG/_tong.txt"
else echo "Bước lỗi: ${FAILED[*]}. Log: $LOG" | tee -a "$LOG/_tong.txt"; exit 1; fi
