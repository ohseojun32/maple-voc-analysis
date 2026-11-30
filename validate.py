"""AI 분류 검수 도구.

1단계: python validate.py sample
   → validation/sample_30.csv 생성 (무작위 30건, 사람 라벨 칸은 비워 둠)
2단계: sample_30.csv를 엑셀로 열어 human_type, human_category, human_pain 칸을 직접 채움
   (AI 라벨 칸은 가리고 제목만 보고 판단하는 게 좋음)
3단계: python validate.py score
   → 항목별 일치율과 불일치 사례를 validation/result.txt에 저장
"""
import sys
from pathlib import Path

import pandas as pd

BASE = Path(__file__).parent
DATA = BASE / "data" / "voc_dataset.csv"
SAMPLE = BASE / "validation" / "sample_30.csv"
RESULT = BASE / "validation" / "result.txt"
FIELDS = ["type", "category", "pain"]


def make_sample(n: int = 30, seed: int = 42) -> None:
    df = pd.read_csv(DATA)
    s = df.sample(n=n, random_state=seed)[["title", "src", "type", "category", "pain"]].copy()
    s = s.rename(columns={f: f"ai_{f}" for f in FIELDS})
    for f in FIELDS:
        s[f"human_{f}"] = ""
    s.to_csv(SAMPLE, index=False, encoding="utf-8-sig")
    print(f"{SAMPLE} 생성 ({n}건). human_* 칸을 채운 뒤 'python validate.py score'를 실행하세요.")


def score() -> None:
    s = pd.read_csv(SAMPLE).fillna("")
    lines = []
    for f in FIELDS:
        rows = s[s[f"human_{f}"] != ""]
        if f == "pain":  # 불편 유형은 건의·불만 글에만 붙으므로 그 글만 비교
            rows = rows[rows["human_type"] == "R"]
        if rows.empty:
            lines.append(f"[{f}] 채워진 사람 라벨이 없음"); continue
        match = (rows[f"ai_{f}"] == rows[f"human_{f}"])
        lines.append(f"[{f}] 일치율 {match.mean():.0%} ({match.sum()}/{len(rows)})")
        for _, r in rows[~match].iterrows():
            lines.append(f"   - {r['title']} | AI: {r[f'ai_{f}']} → 사람: {r[f'human_{f}']}")
    RESULT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "sample":
        make_sample()
    elif cmd == "score":
        score()
    else:
        print(__doc__)
