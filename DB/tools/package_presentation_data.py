"""발표용 데이터 묶음(zip)을 만든다.  주제: 소상공인을 위한 상권 분석 및 홍보

지금까지 모은 자료 중 발표에 쓸 것만 골라 한 폴더 구조로 묶는다. 원본은 바꾸지 않는다.
  · 개인정보 방지: 숏폼 파일의 유튜브 설명(description_300)은 이메일이 섞여 있어 뺀다. 남은 글 칸의 이메일·전화번호도 지운다.
  · 업소 단위 자료(상호·주소)와 큰 원본 CSV(1.4GB)는 넣지 않는다.

실행:  .venv\\Scripts\\python.exe -I tools\\package_presentation_data.py
출력:  발표자료/상권분석_발표_데이터.zip
"""
from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OTHER = Path(r"C:\Users\user\Desktop\실전프로젝트")
SCRATCH = Path(r"C:\Users\user\AppData\Local\Temp\claude\71feef4fd6061907\5b8cb9ff-bef7-4293-a46c-205e33294873\scratchpad")
OUT = ROOT / "발표자료" / "상권분석_발표_데이터.zip"
TOP = "상권분석_발표_데이터"

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?<!\d)0\d{1,2}-\d{3,4}-\d{4}(?!\d)|(?<!\d)01[016-9]\d{7,8}(?!\d)")
# 글 칸에서만 이메일·전화번호를 지운다(영상 번호·주소·숫자 칸은 건드리지 않는다)
TEXT_COLS = {"title", "tags", "caption", "hashtags", "channel_title", "account", "author",
             "music_title", "music_artist", "music_author", "original_audio"}


def clean(s):
    return PHONE.sub("(삭제)", EMAIL.sub("(삭제)", s)) if isinstance(s, str) else s


def csv_bytes(header, rows) -> bytes:
    buf = io.StringIO(newline="")
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")   # 엑셀에서 한글이 깨지지 않게 BOM을 붙인다


# ─────────────── xlsx (표준 라이브러리) ───────────────
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path: Path) -> dict[str, list[list[str]]]:
    z = zipfile.ZipFile(path)
    names = [s.get("name") for s in ET.fromstring(z.read("xl/workbook.xml")).iter(NS + "sheet")]
    out = {}
    for i, nm in enumerate(names, 1):
        rows = []
        for r in ET.fromstring(z.read(f"xl/worksheets/sheet{i}.xml")).iter(NS + "row"):
            cells = {}
            for c in r.iter(NS + "c"):
                v = c.find(NS + "v")
                cells[_col(c.get("r"))] = "".join(t.text or "" for t in c.iter(NS + "t")) if c.get("t") == "inlineStr" else (v.text if v is not None else "")
            rows.append([cells.get(k, "") for k in range(max(cells) + 1)] if cells else [])
        out[nm] = rows
    return out


# ─────────────── 만들 파일들 ───────────────
def gwangju_dong_summary():
    """광주 96개 행정동: 점포 수, 인구, 주민 1,000명당 점포 수 (R1 무료 블록)."""
    rows, base = [], {}
    for f in sorted((OTHER / "분석보고서" / "R1").glob("R1_상권분석_*_202609_v1.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        gu = d["meta"]["scope"]["sigungu_nm"]
        base = d["meta"]
        for r in d["free"]["dong_ranking"]:
            rows.append([gu, r["admin_dong_cd"], r["admin_dong"], r["total"], r["rank_in_region"], r["rank_in_gu"],
                         r["population"], r["households"], r["stores_per_1000"], "Y" if r["low_population"] else "",
                         r["per_capita_rank_in_region"] if r["per_capita_rank_in_region"] is not None else ""])
    head = ["구", "행정동코드", "행정동", "점포수", "광주순위(점포수)", "구내순위(점포수)", "인구", "세대수",
            "주민1000명당점포수", "인구3000명미만", "광주순위(1000명당)"]
    return csv_bytes(head, rows), len(rows), base


def gwangju_gu_summary():
    d = json.loads((OTHER / "분석보고서" / "결과" / "광주_상권지표.json").read_text(encoding="utf-8"))
    keys = list(d["gu"][0].keys())
    rows = [[g.get(k, "") if not isinstance(g.get(k), (list, dict)) else json.dumps(g.get(k), ensure_ascii=False) for k in keys] for g in d["gu"]]
    large = d["gwangju_large"]
    return csv_bytes(keys, rows), csv_bytes(["업종대분류", "점포수"], [[k, v] for k, v in large.items()])


def gwangju_age():
    """광주 96개 행정동의 연령대별 인구 (행안부 15097972 API 응답, 2026-10)."""
    src = SCRATCH / "gj_pop.json"
    gj = json.loads(src.read_text(encoding="utf-8"))
    GU = {"12210", "12240", "12270", "12300", "12330"}
    pat = re.compile(r"^(\d+)세(?:\s*이상)?\s*(남자|여자)$")
    rows = []
    for r in gj:
        code = str(r["행정기관코드"])
        if code[:5] not in GU:
            continue
        age = [0] * 10
        for k, v in r.items():
            m = pat.match(k)
            if m:
                age[min(9, int(m.group(1)) // 10)] += int(v)
        assert sum(age) == r["계"], r["읍면동명"]
        rows.append([r["시군구명"], code[:8], r["읍면동명"], r["기준연월"][:7], r["계"], r["남자"], r["여자"], *age])
    assert len(rows) == 96, len(rows)
    head = ["구", "행정동코드", "행정동", "기준연월", "총인구", "남자", "여자",
            "0~9세", "10~19세", "20~29세", "30~39세", "40~49세", "50~59세", "60~69세", "70~79세", "80~89세", "90세이상"]
    return csv_bytes(head, rows)


def shortform_csvs():
    sheets = read_xlsx(ROOT / "data" / "숏폼_최근2주_원자료.xlsx")
    out, counts, removed = {}, {}, 0
    for nm, rows in sheets.items():
        head = rows[0]
        drop = {i for i, h in enumerate(head) if h == "description_300"}   # 이메일이 섞인 설명
        keep = [i for i in range(len(head)) if i not in drop]
        body = []
        for r in rows[1:]:
            r = r + [""] * (len(head) - len(r))
            new = []
            for i in keep:
                v = clean(r[i]) if head[i] in TEXT_COLS else r[i]
                removed += int(v != r[i])
                new.append(v)
            body.append(new)
        out[nm] = csv_bytes([head[i] for i in keep], body)
        counts[nm] = len(body)
    return out, counts, removed


def trend_videos():
    r = subprocess.run(["git", "-c", "core.quotepath=off", "show", "origin/main:웹사이트/data/trend_videos.json"],
                       cwd=SCRATCH / "gh_sosunggongin", capture_output=True, check=True)
    data = json.loads(r.stdout.decode("utf-8"))
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"), len(data)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    files: dict[str, bytes] = {}
    a_dong, n_dong, meta = gwangju_dong_summary()
    gu_csv, large_csv = gwangju_gu_summary()
    files["2_데이터분석_상권/광주_행정동별_점포_인구_요약.csv"] = a_dong
    files["2_데이터분석_상권/광주_구별_요약.csv"] = gu_csv
    files["2_데이터분석_상권/광주_업종대분류_점포수.csv"] = large_csv
    files["2_데이터분석_상권/광주_행정동별_연령대_인구_202610.csv"] = gwangju_age()
    for name, src in [("광주_상권분석_표.xlsx", OTHER / "분석보고서" / "광주_상권분석_표.xlsx"),
                      ("광주_상권분석보고서_20261124.docx", OTHER / "분석보고서" / "광주_상권분석보고서_20261124.docx"),
                      ("전국_시군구_업종별_점포수_202609.csv", OTHER / "data" / "clean" / "sigungu_category_counts.csv"),
                      ("전국_시군구_음식점_비중_202609.csv", OTHER / "data" / "clean" / "sigungu_food_summary.csv")]:
        files[f"2_데이터분석_상권/{name}"] = src.read_bytes()
    sf, counts, masked = shortform_csvs()
    for nm, b in sf.items():
        files[f"3_데이터분석_홍보_트렌드/숏폼_{nm}.csv"] = b
    tv, n_tv = trend_videos()
    files["3_데이터분석_홍보_트렌드/트렌드영상_랭킹_목록.json"] = tv
    files["4_서비스_화면/상권분석서_시연.html"] = (ROOT / "docs" / "상권분석서_시연.html").read_bytes()
    files["4_서비스_화면/랜딩페이지.html"] = (ROOT / "sosunggongin_landing.html").read_bytes()

    readme = f"""상권분석_발표_데이터  (작성 2026-12-02)
주제: 소상공인을 위한 상권 분석 및 홍보
이 묶음은 발표용 내부 자료입니다. 외부에 다시 퍼뜨리기 전에 아래 "주의"를 확인하세요.

■ 발표 흐름과 파일
1. 소상공인의 고충 (근거: 폐업 현황)
   - 이 묶음에는 폐업 현황 자료가 없습니다(아래 "아직 없는 자료").
2. 데이터 분석 (상권)                                   폴더 2_데이터분석_상권
   - 광주_행정동별_점포_인구_요약.csv   광주 5개 구 {n_dong}개 행정동의 점포 수, 인구, 주민 1,000명당 점포 수
   - 광주_구별_요약.csv, 광주_업종대분류_점포수.csv   구별 규모와 업종 대분류 구성
   - 광주_행정동별_연령대_인구_202610.csv   96개 동의 연령대별 인구(10세 단위)
   - 광주_상권분석_표.xlsx, 광주_상권분석보고서_20261124.docx   2026-11-24에 만든 광주 상권 분석 보고서(초안, 팀 검토 전)
   - 전국_시군구_업종별_점포수_202609.csv, 전국_시군구_음식점_비중_202609.csv   전국 시군구 비교용
3. 데이터 분석 (홍보·트렌드)                           폴더 3_데이터분석_홍보_트렌드
   - 숏폼_유튜브쇼츠.csv({counts.get('유튜브쇼츠', 0)}건), 숏폼_인스타릴스.csv({counts.get('인스타릴스', 0)}건), 숏폼_틱톡.csv({counts.get('틱톡', 0)}건)   최근 2주 숏폼 영상의 조회·좋아요·댓글 등 원자료
   - 트렌드영상_랭킹_목록.json   웹사이트 랭킹에 올린 영상 {n_tv}건(주소, 분야, 순위, 형식 분석)
4. 서비스                                                폴더 4_서비스_화면
   - 상권분석서_시연.html   동·업종을 고르면 무료 요약/유료 상세를 보여 주는 화면(브라우저로 열기)
   - 랜딩페이지.html   서비스 소개 화면(시안)
5. 마무리 멘트: 자료 없음(발표자가 작성)

■ 출처와 기준일
- 점포: 소상공인시장진흥공단 상가(상권)정보(공공데이터포털 15083033), 기준 {meta.get('source_date', '2026-09')}, 광주 5개 구 {meta['counts']['region_places']:,}곳. 이용허락범위 제한 없음(포털 표시).
- 인구: 행정안전부 주민등록 인구(행정동 성별·연령별, 공공데이터포털 15097972), 기준 2026-10. 거주지 기준이며 유동인구가 아닙니다.
- 숏폼: 팀이 모은 파일(최근 2주, 2026-11-11~11-26). 수집 방법과 서비스 이용 조건은 확인 전입니다. 일부 틱톡 행은 로그인 계정 추천 경로로 모은 것으로 보입니다.

■ 주의
- 점포 수는 경쟁 정도를 보는 자료이며, 매출·유동인구·개폐업은 들어 있지 않습니다. "성공"이나 "유망" 같은 표현의 근거로 쓰지 마세요.
- 숏폼 파일에서 유튜브 설명 칸(이메일이 섞여 있음)은 뺐고, 남은 글 칸의 이메일·전화번호는 {masked}건이었고 있으면 "(삭제)"로 바꾸도록 처리했습니다(검사 결과 남은 것 없음). 채널·계정 이름은 출처 표기용으로 남아 있습니다.
- 업소 단위 자료(상호·주소)와 전국 원본 CSV(약 1.4GB)는 넣지 않았습니다.
- 랜딩페이지의 통계(폐업 41,659곳, 27.2%, 21분)는 출처 원문을 아직 확인하지 못해 이 묶음의 근거 자료로 쓰지 마세요.
- csv 파일은 엑셀에서 바로 열면 한글이 정상으로 보입니다(UTF-8 BOM).

■ 아직 없는 자료
- 폐업 현황(고충의 근거): 이 프로젝트에는 폐업 통계 파일이 없습니다. 국세청·중소벤처기업부·소상공인시장진흥공단 같은 공식 통계에서 연도·기준을 확인해 따로 구해야 합니다.
- 유동인구, 매출: 소상공인365 API 호출 방법을 확인한 뒤 추가할 수 있습니다.
"""
    files["README.txt"] = ("\ufeff" + readme).encode("utf-8")

    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, data in files.items():
            z.writestr(f"{TOP}/{arc}", data)
    print("만듦:", OUT.relative_to(ROOT), f"({OUT.stat().st_size/1024:.0f}KB, 파일 {len(files)}개)")
    for arc, data in files.items():
        print(f"  {len(data)/1024:8.1f}KB  {arc}")
    print("숏폼 이메일·전화 지운 칸:", masked)


if __name__ == "__main__":
    main()
