"""메이플스토리 유저 건의·불만 데이터 정리 및 집계.

사용법:
    python analyze.py                       # data/raw_posts.csv 사용 (원자료, 비공개)
    python analyze.py data/sample_posts.csv # 합성 샘플로 동작 확인

출력:
    data/voc_dataset.csv   정리된 데이터 (게시글 제목 포함 → 공개하지 않음)
    output/summary.txt     집계 결과 (합성 샘플은 output_sample/에 저장) (숫자만, 게시글 제목 없음)
    output/chart_*.png     차트
"""
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt
from matplotlib import font_manager

BASE = Path(__file__).parent
DATA = BASE / "data"
COLLECTED_ON = date(2026, 11, 30)

# 특정 이슈명을 넣지 않은 검색어. 주제 분포는 이 검색어로 걸린 글만으로 집계한다.
GENERIC_QUERIES = {"개선", "불편", "겨울", "완화", "해줘"}
# 이슈가 뜬 것을 보고 추가한 검색어. 화제성 참고 지표로만 쓴다.
ISSUE_QUERIES = ["도핑", "유챔"]

# ---------- 한글 폰트 ----------
for f in font_manager.findSystemFonts():
    if "NotoSansCJK" in f and "Regular" in f:
        font_manager.fontManager.addfont(f)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
        break
plt.rcParams["axes.unicode_minus"] = False

TYPE_LABEL = {"R": "건의·불만", "E": "기대·예측", "Q": "질문·정보", "C": "잡담·의견"}

src_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "raw_posts.csv"
if not src_path.exists():
    sys.exit(f"{src_path} 가 없습니다. 원자료는 비공개입니다. "
             "동작 확인은 'python analyze.py data/sample_posts.csv'로 하세요.")
raw = pd.read_csv(src_path, dtype={"date_raw": str})
# 합성 샘플로 돌릴 때는 실제 결과(output/)를 덮어쓰지 않도록 따로 저장한다.
OUT = BASE / ("output" if src_path.name == "raw_posts.csv" else "output_sample")
OUT.mkdir(exist_ok=True)
VOC_PATH = DATA / ("voc_dataset.csv" if src_path.name == "raw_posts.csv" else "voc_sample.csv")


# ---------- 날짜·시각 복원 ----------
# 인벤 목록은 최근 글을 'HH:MM'으로만 보여준다. 목록은 최신순이므로
# 시각이 앞 글보다 커지면 하루 전으로 넘어간 것으로 본다.
# 'MM-DD'만 있는 글은 시각을 알 수 없으므로 timestamp를 비워 둔다.
def resolve(group: pd.DataFrame) -> pd.DataFrame:
    g = group.sort_values("ord")
    day, prev, dates, stamps = COLLECTED_ON, None, [], []
    for raw_d in g["date_raw"]:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_d):
            dates.append(pd.Timestamp(raw_d)); stamps.append(pd.NaT); continue
        if re.fullmatch(r"\d{2}-\d{2}", raw_d):
            dates.append(pd.Timestamp(f"{COLLECTED_ON.year}-{raw_d}")); stamps.append(pd.NaT); continue
        hh, mm = map(int, raw_d.split(":"))
        t = hh * 60 + mm
        if prev is not None and t > prev:
            day -= timedelta(days=1)
        prev = t
        d = pd.Timestamp(day)
        dates.append(d); stamps.append(d + pd.Timedelta(minutes=t))
    return pd.DataFrame({"date": dates, "ts": stamps}, index=g.index)

raw = raw.join(pd.concat([resolve(g) for _, g in raw.groupby(["src", "query"])]))

# ---------- 중복 제거 (여러 검색어에 걸린 같은 글) ----------
raw["key"] = raw["title"].str.replace(r"\s+", "", regex=True)
hits = raw.groupby("key")["query"].apply(lambda s: "|".join(sorted(set(s))))
df = raw.drop_duplicates("key").copy()
df["queries_hit"] = df["key"].map(hits)
df["type_label"] = df["type"].map(TYPE_LABEL)
df.drop(columns=["key", "ord", "date_raw"]).sort_values(["src", "date"], ascending=[True, False]) \
  .to_csv(VOC_PATH, index=False, encoding="utf-8-sig")

recent = df[df["src"] == "자유"]
board = df[df["src"] == "바란다"]
generic = recent[recent["queries_hit"].apply(lambda q: bool(GENERIC_QUERIES & set(q.split("|"))))]
gR = generic[generic["type"] == "R"]
R = recent[recent["type"] == "R"]

lines = []
p = lines.append
p("※ 모든 라벨은 AI(Claude) 1차 분류 결과. 도핑 건의 27건만 직접 확인(27/27 일치), 나머지는 미검수.")
p(f"수집일: {COLLECTED_ON}")
p(f"원본 행 {len(raw)}개 → 중복 제거 후 {len(df)}개")
if len(board):
    p(f"  - 건의 게시판: {len(board)}개 ({board['date'].min():%Y-%m-%d} ~ {board['date'].max():%Y-%m-%d})")
p(f"  - 자유게시판 검색: {len(recent)}개 ({recent['date'].min():%m-%d} ~ {recent['date'].max():%m-%d})")

p("\n[1] 글 유형 분포 (자유게시판 전체 검색 표본)")
p(recent["type_label"].value_counts().to_string())

p(f"\n[2] 특정 이슈명을 제외한 검색어 표본: {len(generic)}건, 그중 건의·불만 {len(gR)}건")
p("주제 분포")
p(gR["category"].value_counts().to_string())
p("불편 유형")
p(gR["pain"].value_counts().to_string())

p(f"\n[3] 참고: 이슈명 검색어까지 포함한 전체 건의·불만 {len(R)}건의 주제 분포 (이슈 주제가 과대 집계됨)")
p(R["category"].value_counts().to_string())

if len(board):
    p("\n[4] 건의 게시판 표본의 불편 유형 (게시판 성격·수집 방식이 달라 [2]와 직접 비교하지 않음)")
    p(board[board["type"] == "R"]["pain"].value_counts().to_string())

p("\n[5] 기대·예측 글의 주제 분포 (자유게시판 전체 검색 표본)")
p(recent[recent["type"] == "E"]["category"].value_counts().to_string())

dop = recent[recent["category"] == "도핑·버프"]
dR = dop[dop["type"] == "R"]
p(f"\n[6] 도핑·버프 주제 글 {len(dop)}건 내부 구성")
p(dop["type_label"].value_counts().to_string())
p(f"그중 건의·불만 {len(dR)}건의 불편 유형")
p(dR["pain"].value_counts().to_string())

# ---------- 화제성 참고 지표: 같은 시간창에서 키워드별 글 수 ----------
# 시각(HH:MM)이 있는 글만 사용하고, 세 검색어 모두 시각 정보가 있는 구간으로 시간창을 맞춘다.
# 검색 결과 첫 페이지(최대 70건)만 수집했으므로 실제 글 수의 하한일 뿐이다.
vel_queries = ["도핑", "겨울", "유챔"]
timed = raw[raw["query"].isin(vel_queries) & raw["ts"].notna()]
counts = {}
if not timed.empty:
    win_start = timed.groupby("query")["ts"].min().max()
    win_end = timed["ts"].max()
    hours = (win_end - win_start).total_seconds() / 3600
    in_win = timed[(timed["ts"] >= win_start) & (timed["ts"] <= win_end)]
    counts = in_win.drop_duplicates(["query", "key"]).groupby("query").size().reindex(vel_queries, fill_value=0)
    p(f"\n[7] 화제성 참고 지표: {win_start:%m-%d %H:%M} ~ {win_end:%m-%d %H:%M} ({hours:.1f}시간) 동안 제목에 키워드가 들어간 글 수")
    for q in vel_queries:
        p(f"  {q}: {counts[q]}건")
    p("  ※ 시간창 시작점을 '세 검색어의 첫 페이지가 모두 덮는 가장 늦은 시각'으로 잡아, 창 안의 글은 빠짐없이 포함된다.")
    p("  ※ 단, 하루 중 10시간 남짓의 단일 구간이라 일시적 화제일 수 있으므로 배수로 일반화하지 않는다.")

(OUT / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))

# ---------- 차트 ----------
C_MAIN, C_SUB, C_GRAY = "#2F6FDE", "#8FB3EF", "#C9CED6"
NOTE = "AI 1차 분류 기준 · 도핑 건의 27건만 직접 확인"

def hbar(series, title, fname, highlight=1, xlabel="글 수"):
    s = series.sort_values()
    colors = [C_GRAY] * len(s)
    for i in range(1, min(highlight, len(s)) + 1):
        colors[-i] = C_MAIN
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(s) + 1.6))
    ax.barh(s.index, s.values, color=colors)
    for i, v in enumerate(s.values):
        ax.text(v + max(s.values) * 0.01, i, str(v), va="center", fontsize=10)
    ax.set_title(title, fontsize=13, loc="left", pad=12)
    ax.set_xlabel(xlabel)
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(0.99, 0.01, NOTE, ha="right", fontsize=8, color="#777")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT / fname, dpi=160)
    plt.close(fig)

hbar(gR["category"].value_counts(),
     f"건의·불만 주제 (특정 이슈명 제외 검색어 표본 {len(gR)}건)", "chart_1_request_topics.png", highlight=2)
known = gR[gR["pain"] != "기타"]
hbar(known["pain"].value_counts(),
     f"건의·불만의 불편 유형 (같은 표본, 유형 판단 가능 {len(known)}건)", "chart_2_pain_types.png")
hbar(recent[recent["type"] == "E"]["category"].value_counts(),
     "겨울 업데이트 기대·예측 주제 (자유게시판 검색 표본)", "chart_3_expectations.png", highlight=2)

if len(board):
    by = board[board["type"] == "R"]["pain"].value_counts(normalize=True) * 100
    gy = gR["pain"].value_counts(normalize=True) * 100
    cmp = pd.DataFrame({"건의 게시판 (1년, 목록 1페이지)": by,
                        "자유게시판 (4일, 이슈명 제외 검색)": gy}).fillna(0).sort_values(by="자유게시판 (4일, 이슈명 제외 검색)")
    fig, ax = plt.subplots(figsize=(8, 5))
    y = range(len(cmp))
    ax.barh([i + 0.2 for i in y], cmp.iloc[:, 1], height=0.4, color=C_MAIN, label=cmp.columns[1])
    ax.barh([i - 0.2 for i in y], cmp.iloc[:, 0], height=0.4, color=C_SUB, label=cmp.columns[0])
    ax.set_yticks(list(y)); ax.set_yticklabels(cmp.index)
    ax.set_xlabel("비율 (%)")
    ax.set_title("두 표본에서 자주 보인 불편 유형 (게시판 성격·수집 방식이 다름)", fontsize=12, loc="left", pad=12)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(0.99, 0.01, NOTE, ha="right", fontsize=8, color="#777")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(OUT / "chart_4_pain_compare.png", dpi=160); plt.close(fig)

if len(counts):
    hbar(counts, f"같은 시간창(11월 30일 {hours:.0f}시간) 제목 키워드별 글 수",
         "chart_5_keyword_volume.png", xlabel="제목에 키워드가 들어간 글 수")
