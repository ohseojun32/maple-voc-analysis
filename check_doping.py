"""도핑 관련 건의·불만 27건 직접 확인 도구.

1단계: python check_doping.py make
   → data/doping_check.csv 생성 (제목만 보이고 AI 라벨은 숨김)
2단계: doping_check.csv를 엑셀로 열어 두 칸을 채운다
   - is_request : 실제로 시스템 변경을 요구하는 글이면 O, 아니면 X
   - my_pain    : 반복조작 / 공정성 / 정보 / 기타 중 하나 (is_request가 X면 비워 둠)
       반복조작 = 버프를 쓰는 행동 자체가 번거로움 (간소화·통합·삭제·프리셋)
       공정성   = 파티원끼리 준비·부담이 공평하지 않음 (버프 안 쓰는 파티원 등)
       정보     = 버프 상태를 알 수 없음 (남은 시간, 파티원 사용 여부)
3단계: python check_doping.py score
   → AI 분류와 비교 결과, README에 넣을 문장 출력

data/doping_check.csv에는 게시글 제목이 들어 있으므로 커밋하지 않는다 (.gitignore에 포함).
"""
import sys
from pathlib import Path

import pandas as pd

BASE = Path(__file__).parent
SRC = BASE / "data" / "voc_dataset.csv"
CHECK = BASE / "data" / "doping_check.csv"
AI_TO_MINE = {"반복조작": "반복조작", "파티·소셜": "공정성", "정보·가시성": "정보", "기타": "기타"}


def target() -> pd.DataFrame:
    df = pd.read_csv(SRC)
    t = df[(df["src"] == "자유") & (df["category"] == "도핑·버프") & (df["type"] == "R")].copy()
    t = t.reset_index(drop=True)
    t["no"] = t.index + 1
    return t


def make() -> None:
    t = target()
    out = t[["no", "title"]].copy()
    out["is_request"] = ""
    out["my_pain"] = ""
    out.to_csv(CHECK, index=False, encoding="utf-8-sig")
    print(f"{CHECK} 생성 ({len(out)}건). 두 칸을 채운 뒤 'python check_doping.py score'를 실행하세요.")


def score() -> None:
    t = target()
    mine = pd.read_csv(CHECK).fillna("")
    m = t.merge(mine[["no", "is_request", "my_pain"]], on="no")
    m["ai_pain"] = m["pain"].map(AI_TO_MINE)
    n = len(m)

    req = m[m["is_request"].str.upper() == "O"]
    print(f"[1] 건의·불만이 맞다고 본 글: {len(req)}/{n}건")
    for _, r in m[m["is_request"].str.upper() != "O"].iterrows():
        print(f"    - 건의 아님: {r['title']}")

    agree = (req["ai_pain"] == req["my_pain"])
    print(f"\n[2] 불편 유형이 AI와 같은 글: {agree.sum()}/{len(req)}건")
    for _, r in req[~agree].iterrows():
        print(f"    - {r['title']} | AI: {r['ai_pain']} → 나: {r['my_pain']}")

    counts = req["my_pain"].value_counts()
    print("\n[3] 직접 분류한 불편 유형")
    print(counts.to_string())

    rep = counts.get("반복조작", 0)
    print("\n[README에 넣을 문장]")
    print(f"도핑·버프 관련 건의·불만으로 분류된 {n}건을 직접 확인한 결과, "
          f"{len(req)}건이 실제 건의였고 그중 {rep}건이 반복 사용 조작에 대한 요구였다. "
          f"AI 분류와 불편 유형이 일치한 글은 {agree.sum()}/{len(req)}건이었다.")


if __name__ == "__main__":
    {"make": make, "score": score}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
