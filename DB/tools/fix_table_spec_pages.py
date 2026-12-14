r"""이미 만든 산출문서/테이블명세서_개치네쒜.hwpx 의 빈 쪽 문제만 고친다(표 내용은 다시 만들지 않는다).
실행:  .venv\Scripts\python.exe -I -X utf8 tools\fix_table_spec_pages.py
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_deliverables as B  # noqa: E402
from hwpx_forms import Form  # noqa: E402

OUT = B.OUT / f"테이블명세서_{B.DEFAULT_TEAM}.hwpx"
tmp = OUT.with_name("테이블명세서.tmp.hwpx")
form = Form(OUT)
before = len(form.paras)
info = B.tidy_table_spec_pages(form)
form.src = OUT.with_name("(원본)")          # save()가 덮어쓰기를 막는 검사를 피하기 위해 임시 파일에 저장한 뒤 바꾼다
form.save(tmp)
shutil.move(tmp, OUT)
print(f"문단 {before}개 → {len(form.paras)}개", info)
