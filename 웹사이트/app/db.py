"""DB 연결. 영남·순관의 DB로 바꿀 때는 SSG_DATABASE_URL 또는 이 파일의 연결과
적재 함수(replace_tables)만 바꾸면 된다. 테이블 구조(계약)는 models.py에 있다."""
from sqlalchemy import create_engine, delete, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import DATABASE_URL

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
Base = declarative_base()


def init_db() -> None:
    from . import models  # noqa: F401  (테이블 등록)
    Base.metadata.create_all(engine)
    _add_missing_columns()


# 테이블을 만든 뒤에 늘어난 열. create_all은 기존 테이블을 고치지 않으므로 여기서 붙인다.
_ADDED_COLUMNS = {
    "leads": (("adong_code", "VARCHAR(10)"), ("adong_name", "VARCHAR(30)"),
              ("access_token", "VARCHAR(64)")),
    "members": (("supabase_id", "VARCHAR(40)"),),
    "content_requests": (("channel", "VARCHAR(20)"), ("store_name", "VARCHAR(60)"),
                         ("trend_id", "INTEGER"), ("amount", "INTEGER")),
}


def _add_missing_columns() -> None:
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, cols in _ADDED_COLUMNS.items():
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols:
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def replace_tables(frames: dict) -> None:
    """{테이블명: DataFrame}으로 분석용 테이블을 통째로 교체한다.
    신청자(leads)·콘텐츠 신청(content_requests)은 건드리지 않는다."""
    from . import models
    init_db()
    names = list(frames)
    with engine.begin() as conn:
        for name in reversed(models.DATA_TABLES):
            if name in names:
                conn.execute(delete(Base.metadata.tables[name]))
        for name in models.DATA_TABLES:
            if name in frames:
                frames[name].to_sql(name, conn, if_exists="append", index=False,
                                    chunksize=5000)
