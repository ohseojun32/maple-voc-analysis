"""메이플스토리 유저 건의·불만 데이터 정리 및 집계.

입력: data/raw_posts.csv (인벤 게시판 목록에서 수집한 제목·조회·추천 + 분류 라벨)
출력: data/voc_dataset.csv, output/summary.txt, output/chart_*.png
"""
import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt
from matplotlib import font_manager

BASE = Path(__file__).parent
DATA = BASE / "data"
OUT = BASE / "output"
OUT.mkdir(exist_ok=True)
COLLECTED_ON = date(2026, 11, 30)

# ---------- 한글 폰트 ----------
for f in font_manager.findSystemFonts():
    if "NotoSansCJK" in f and "Regular" in f:
        font_manager.fontManager.addfont(f)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
        break
plt.rcParams["axes.unicode_minus"] = False

TYPE_LABEL = {"R": "건의·불만", "E": "기대·예측", "Q": "질문·정보", "C": "잡담·의견"}

raw = pd.read_csv(DATA / "raw_posts.csv")

# ---------- 날짜 복원 ----------
# 인벤 목록은 오늘·어제 글을 'HH:MM'으로만 보여준다.
# 목록은 최신순이므로, 시각이 앞 글보다 커지면 하루 전으로 넘어간 것으로 본다.
def resolve_dates(group: pd.DataFrame) -> pd.Series:
    day, prev, out = COLLECTED_ON, None, []
    for raw_d in group.sort_values("ord")["date_raw"]:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_d):
            out.append(pd.Timestamp(raw_d)); continue
        if re.fullmatch(r"\d{2}-\d{2}", raw_d):
            out.append(pd.Timestamp(f"2026-{raw_d}")); continue
        hh, mm = map(int, raw_d.split(":"))
        t = hh * 60 + mm
        if prev is not None and t > prev:
            day -= timedelta(days=1)
        prev = t
        out.append(pd.Timestamp(day))
    return pd.Series(out, index=group.sort_values("ord").index)

raw["date"] = pd.concat([resolve_dates(g) for _, g in raw.groupby(["src", "query"])])

# ---------- 중복 제거 (여러 검색어에 걸린 같은 글) ----------
raw["key"] = raw["title"].str.replace(r"\s+", "", regex=True)
hits = raw.groupby("key")["query"].apply(lambda s: "|".join(sorted(set(s))))
df = raw.drop_duplicates("key").copy()
df["queries_hit"] = df["key"].map(hits)
df["type_label"] = df["type"].map(TYPE_LABEL)
df = df.drop(columns=["key", "ord", "date_raw"]).sort_values(["src", "date"], ascending=[True, False])
df.to_csv(DATA / "voc_dataset.csv", index=False, encoding="utf-8-sig")

recent = df[df["src"] == "자유"]
year = df[df["src"] == "바란다"]
lines = []
p = lines.append

p(f"수집일: {COLLECTED_ON}")
p(f"원본 행 {len(raw)}개 → 중복 제거 후 {len(df)}개")
p(f"  - 인벤 바란다 게시판 (건의 전용, {year['date'].min():%Y-%m-%d} ~ {year['date'].max():%Y-%m-%d}): {len(year)}개")
p(f"  - 인벤 자유게시판 키워드 검색 ({recent['date'].min():%m-%d} ~ {recent['date'].max():%m-%d}): {len(recent)}개")

p("\n[1] 글 유형 분포 (자유게시판, 최근 4일)")
p(recent["type_label"].value_counts().to_string())

R = recent[recent["type"] == "R"]
RE = recent[recent["type"].isin(["R", "E"])]
p(f"\n[2] 건의·불만(R) {len(R)}건의 주제 분포 (자유게시판)")
p(R["category"].value_counts().to_string())
p(f"\n[3] 건의·불만(R)의 불편 유형 (자유게시판)")
p(R["pain"].value_counts().to_string())
p(f"\n[4] 건의·불만(R)의 불편 유형 (바란다 게시판, 1년)")
p(year[year["type"] == "R"]["pain"].value_counts().to_string())
p(f"\n[5] 기대·예측(E) {len(recent[recent.type=='E'])}건의 주제 분포 (겨울 업데이트에 무엇을 기대하나)")
p(recent[recent["type"] == "E"]["category"].value_counts().to_string())

p("\n[6] 도핑·버프 주제 글 내부 구성 (자유게시판)")
dop = recent[recent["category"] == "도핑·버프"]
p(dop["type_label"].value_counts().to_string())
p(dop[dop["type"] == "R"]["pain"].value_counts().to_string())

p("\n[7] 주제별 조회수 합계 (자유게시판, 조회 1만 이상 단일 글은 제외)")
p(recent[recent["views"] < 10000].groupby("category")["views"].sum().sort_values(ascending=False).to_string())

p("\n[8] 조회수 상위 건의·불만 글 (자유게시판)")
p(R.nlargest(8, "views")[["title", "views", "category", "pain"]].to_string(index=False))

p("\n[9] 편향 점검: 중립 검색어(개선·불편·겨울·완화·해줘)로 걸린 글만 집계")
NEUTRAL = {"개선", "불편", "겨울", "완화", "해줘"}
neu = recent[recent["queries_hit"].apply(lambda q: bool(NEUTRAL & set(q.split("|"))))]
nR = neu[neu["type"] == "R"]
p(f"중립 표본 {len(neu)}건 중 건의·불만 {len(nR)}건")
p(nR["category"].value_counts().to_string())
p(nR["pain"].value_counts().to_string())

p("\n[10] 키워드별 게시 속도 (검색 결과 1페이지 기준)")
for q in ["도핑", "유챔", "겨울"]:
    g = raw[(raw["query"] == q)].sort_values("ord")
    first, last = g.iloc[0], g.iloc[-1]
    def ts(row):
        d = row["date"]
        if ":" in row["date_raw"]:
            h, m = map(int, row["date_raw"].split(":"))
            return d + pd.Timedelta(hours=h, minutes=m)
        return d + pd.Timedelta(hours=12)  # 날짜만 있으면 정오로 근사
    hours = (ts(first) - ts(last)).total_seconds() / 3600
    p(f"  {q}: {len(g)}건 / 약 {hours:.0f}시간 → 시간당 {len(g)/hours:.1f}건")

(OUT / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))

# ---------- 차트 ----------
C_MAIN, C_SUB, C_GRAY = "#2F6FDE", "#8FB3EF", "#C9CED6"

def hbar(series, title, fname, highlight=1, xlabel="글 수"):
    s = series.sort_values()
    colors = [C_GRAY] * len(s)
    for i in range(1, highlight + 1):
        colors[-i] = C_MAIN
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(s) + 1.4))
    ax.barh(s.index, s.values, color=colors)
    for i, v in enumerate(s.values):
        ax.text(v + max(s.values) * 0.01, i, str(v), va="center", fontsize=10)
    ax.set_title(title, fontsize=13, loc="left", pad=12)
    ax.set_xlabel(xlabel)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / fname, dpi=160)
    plt.close(fig)

hbar(nR["category"].value_counts(), f"쇼케이스 직전 건의·불만 주제 (중립 검색어 표본 {len(nR)}건)", "chart_1_request_topics.png", highlight=2)
hbar(nR[nR["pain"]!="기타"]["pain"].value_counts(), f"건의·불만의 불편 유형 (중립 표본, 분류 가능 {len(nR[nR.pain!='기타'])}건)", "chart_2_pain_types.png", highlight=1)
hbar(recent[recent["type"] == "E"]["category"].value_counts(), "겨울 업데이트 기대·예측 주제 (자유게시판)", "chart_3_expectations.png", highlight=2)

# 출처 비교: 1년 건의 게시판 vs 최근 자유게시판
yr = year[year["type"] == "R"]["pain"].value_counts(normalize=True) * 100
rc = nR["pain"].value_counts(normalize=True) * 100
cmp = pd.DataFrame({"바란다 게시판 (1년)": yr, "자유게시판 (최근 4일)": rc}).fillna(0).sort_values("자유게시판 (최근 4일)")
fig, ax = plt.subplots(figsize=(8, 5))
y = range(len(cmp))
ax.barh([i + 0.2 for i in y], cmp.iloc[:, 1], height=0.4, color=C_MAIN, label=cmp.columns[1])
ax.barh([i - 0.2 for i in y], cmp.iloc[:, 0], height=0.4, color=C_SUB, label=cmp.columns[0])
ax.set_yticks(list(y)); ax.set_yticklabels(cmp.index)
ax.set_xlabel("비율 (%)")
ax.set_title("불편 유형 비율: 1년 누적 vs 쇼케이스 직전", fontsize=13, loc="left", pad=12)
ax.legend(frameon=False, loc="lower right")
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(OUT / "chart_4_pain_compare.png", dpi=160); plt.close(fig)

# 키워드 게시 속도
vel = pd.Series({"도핑": 6.6, "겨울": 1.4, "유챔": 0.9})
fig, ax = plt.subplots(figsize=(8, 2.8))
ax.barh(vel.index[::-1], vel.values[::-1], color=[C_GRAY, C_GRAY, C_MAIN])
for i, v in enumerate(vel.values[::-1]):
    ax.text(v + 0.08, i, f"시간당 {v}건", va="center", fontsize=10)
ax.set_title("키워드별 게시 속도 (11월 27~30일, 인벤 자유게시판)", fontsize=13, loc="left", pad=12)
ax.set_xlabel("제목에 키워드가 들어간 글 수 / 시간")
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(OUT / "chart_5_keyword_velocity.png", dpi=160); plt.close(fig)
