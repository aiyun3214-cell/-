r"""웹사이트가 Supabase(PostgreSQL)에 붙을 수 있는지 읽기 전용으로 점검한다. 값(행 내용)은 읽거나 출력하지 않는다.

점검: (1) SSG_DATABASE_URL 로 연결, (2) 웹사이트 모델(app/models.py, app/trends/models.py)의 표가 있는지,
      (3) 모델의 칸이 DB에 있는지, (4) 모델이 모르는 필수(NOT NULL, 기본값 없음) 칸이 DB에 있는지.
주소는 환경변수 SSG_DATABASE_URL 에서만 읽고 출력하지 않는다(비밀번호가 들어 있다).

실행:  pip install sqlalchemy psycopg2-binary
       $env:SSG_DATABASE_URL = "postgresql+psycopg2://postgres:<비밀번호>@<호스트>:5432/postgres"
       python tools/check_web_db.py <웹사이트 폴더 경로>
종료 코드: 모두 맞으면 0, 아니면 1.
"""
from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")


def parse_models(path: Path) -> dict[str, dict[str, dict]]:
    """models.py 를 실행하지 않고 읽어 {표: {칸: {nn, has_default, length}}} 를 만든다."""
    out: dict[str, dict[str, dict]] = {}
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
        table, cols = None, {}
        for st in cls.body:
            if not (isinstance(st, ast.Assign) and isinstance(st.targets[0], ast.Name)):
                continue
            name = st.targets[0].id
            if name == "__tablename__":
                table = st.value.value
            elif isinstance(st.value, ast.Call) and getattr(st.value.func, "id", "") == "Column":
                kw = {k.arg: k.value for k in st.value.keywords}
                pk = isinstance(kw.get("primary_key"), ast.Constant) and bool(kw["primary_key"].value)
                nn = pk or (isinstance(kw.get("nullable"), ast.Constant) and kw["nullable"].value is False)
                typ = ast.unparse(st.value.args[0]) if st.value.args else ""
                length = int(typ[7:-1]) if typ.startswith("String(") and typ[7:-1].isdigit() else None
                cols[name] = {"nn": nn, "has_default": "default" in kw, "pk": pk, "length": length}
        if table:
            out[table] = cols
    return out


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    web = Path(sys.argv[1])
    files = [web / "app" / "models.py", web / "app" / "trends" / "models.py"]
    for f in files:
        if not f.exists():
            print(f"[오류] 웹사이트 파일을 찾지 못했습니다: {f}")
            return 1
    url = os.environ.get("SSG_DATABASE_URL", "").strip()
    if not url.startswith("postgresql"):
        print("[오류] 환경변수 SSG_DATABASE_URL 이 없거나 postgresql 로 시작하지 않습니다(값은 출력하지 않음).")
        return 1
    try:
        from sqlalchemy import create_engine, inspect
    except ImportError:
        print("[오류] pip install sqlalchemy psycopg2-binary 를 먼저 하세요.")
        return 1

    models: dict[str, dict[str, dict]] = {}
    for f in files:
        models.update(parse_models(f))
    bad = 0
    try:
        eng = create_engine(url, future=True, pool_pre_ping=True)
        with eng.connect():
            print("[통과] 연결 성공")
        insp = inspect(eng)
        have_tables = set(insp.get_table_names(schema="public"))
    except Exception as e:  # 비밀번호가 메시지에 섞이지 않게 종류만 보여 준다
        print(f"[오류] 연결 또는 표 목록 읽기 실패: {type(e).__name__}")
        return 1

    for table, cols in sorted(models.items()):
        if table not in have_tables:
            print(f"[실패] 표 없음: {table}  (20261210_a SQL 을 먼저 실행하세요)")
            bad += 1
            continue
        db_cols = {c["name"]: c for c in insp.get_columns(table, schema="public")}
        missing = [c for c in cols if c not in db_cols]
        extra_required = [n for n, c in db_cols.items()
                          if n not in cols and not c["nullable"] and c.get("default") is None and not c.get("autoincrement")
                          and n not in {p for p in insp.get_pk_constraint(table, schema="public").get("constrained_columns", [])}]
        short = [(n, cols[n]["length"], getattr(db_cols[n]["type"], "length", None)) for n in cols
                 if n in db_cols and cols[n]["length"] and getattr(db_cols[n]["type"], "length", None)
                 and cols[n]["length"] > db_cols[n]["type"].length]
        if missing or extra_required or short:
            bad += 1
            print(f"[실패] {table}: DB에 없는 칸 {missing} / 모델이 모르는 필수 칸 {extra_required} / DB 글자 수가 더 짧은 칸 {short}")
        else:
            print(f"[통과] {table}: 칸 {len(cols)}개 확인")
    print(f"\n요약: 표 {len(models)}개 중 문제 {bad}개")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
