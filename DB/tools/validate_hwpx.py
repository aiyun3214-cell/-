r"""산출문서(hwpx)의 구조 검사 (표준 라이브러리만 사용).

만든 문서마다 다음을 확인한다: 표의 행 수·칸 번호·칸 합·폭이 맞는지, 표 번호가 겹치지 않는지,
그리고 section0.xml 외의 파일이 원본 양식과 같은지. 한글 프로그램에서 열어 보는 것을 대신하지는 못한다.

실행:  .venv\Scripts\python.exe -I tools\validate_hwpx.py     (문제가 있으면 종료 코드 1)
"""
import collections
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
OUT, FORMS = ROOT / "산출문서", ROOT / "산출문서양식"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
TEAM = "개치네쒜"   # tools/build_deliverables.py 의 DEFAULT_TEAM 과 같게
tpl = {f"테이블명세서_{TEAM}":"테이블명세서_팀명",f"데이터베이스요구사항분석서_{TEAM}":"데이터베이스요구사항분석서_팀명",f"데이터_명세서_{TEAM}":"데이터_명세서_양식"}
bad = 0
for out, src in tpl.items():
    zo = zipfile.ZipFile(OUT / f"{out}.hwpx")
    zs = zipfile.ZipFile(FORMS / f"{src}.hwpx")
    same_other = all(zo.read(n) == zs.read(n) for n in zs.namelist() if n != "Contents/section0.xml")
    names_same = zo.namelist() == zs.namelist()
    root = ET.fromstring(zo.read("Contents/section0.xml"))
    ids = []
    problems = []
    for ti, t in enumerate(root.iter(HP+"tbl")):
        ids.append(t.get("id"))
        trs = t.findall(HP+"tr")
        if int(t.get("rowCnt")) != len(trs): problems.append(f"표{ti} rowCnt")
        colcnt = int(t.get("colCnt"))
        wsum_first = 0
        for r, tr in enumerate(trs):
            span_sum = 0
            for tc in tr.findall(HP+"tc"):
                a = tc.find(HP+"cellAddr"); sp = tc.find(HP+"cellSpan")
                if int(a.get("rowAddr")) != r: problems.append(f"표{ti} 행{r} rowAddr={a.get('rowAddr')}")
                if int(a.get("colAddr")) != span_sum: problems.append(f"표{ti} 행{r} colAddr={a.get('colAddr')} 기대 {span_sum}")
                span_sum += int(sp.get("colSpan"))
                if r == 0: wsum_first += int(tc.find(HP+"cellSz").get("width"))
                if tc.find(HP+"subList") is None or not tc.find(HP+"subList").findall(HP+"p"): problems.append(f"표{ti} 행{r} 빈 칸 구조")
            if span_sum != colcnt: problems.append(f"표{ti} 행{r} 칸 합 {span_sum} != {colcnt}")
        w = int(t.find(HP+"sz").get("width"))
        if w != wsum_first: problems.append(f"표{ti} 폭 sz={w} 첫 행 합={wsum_first}")
    dup = [k for k, v in collections.Counter(ids).items() if v > 1]
    print(f"{out}: 표 {len(ids)}개 | 다른 파일 동일 {same_other} | 항목 순서 동일 {names_same} | 표 id 중복 {dup or '없음'} | 문제 {len(problems)}건")
    for p in problems[:8]: print("   -", p)
    bad += len(problems) + len(dup) + (0 if same_other and names_same else 1)
print("총 문제:", bad)
sys.exit(1 if bad else 0)
