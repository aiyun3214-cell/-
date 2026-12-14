"""테이블 정의. 분석 테이블(DATA_TABLES)은 영남·순관의 결과로 교체될 수 있는 계약이다.
웹 화면은 이 테이블의 컬럼만 읽는다."""
from datetime import datetime

from sqlalchemy import Column, DateTime, Float, Index, Integer, String, Text

from .db import Base


# ---------------- 분석 데이터 (적재 대상) ----------------
class Store(Base):
    """상가(상권)정보 점포 1행. 상가업소번호가 기본키."""
    __tablename__ = "stores"
    store_id = Column(String(30), primary_key=True)
    region = Column(String(10), nullable=False)          # 광주 / 전남
    sigungu_code = Column(String(5), nullable=False)
    sigungu_name = Column(String(20), nullable=False)
    adong_code = Column(String(10), nullable=False)       # 행정동코드(동명은 중복되므로 코드로 구분)
    adong_name = Column(String(30), nullable=False)
    large_code = Column(String(4), nullable=False)
    large_name = Column(String(20), nullable=False)
    mid_code = Column(String(6), nullable=False)
    mid_name = Column(String(40), nullable=False)
    sub_code = Column(String(8), nullable=False)
    sub_name = Column(String(60), nullable=False)
    name = Column(String(200))                            # 상호
    branch = Column(String(100))                          # 지점명
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    __table_args__ = (
        Index("ix_stores_gu_cat", "sigungu_code", "large_code", "mid_code", "sub_code"),
        Index("ix_stores_dong", "adong_code"),
    )


class StoreGrid(Base):
    """점포가 속한 250m 격자."""
    __tablename__ = "metric_store_grid"
    store_id = Column(String(30), primary_key=True)
    grid_id = Column(String(20), nullable=False, index=True)


class Grid(Base):
    __tablename__ = "metric_grid"
    grid_id = Column(String(20), primary_key=True)
    center_lat = Column(Float, nullable=False)
    center_lon = Column(Float, nullable=False)
    adong_code = Column(String(10))                       # 격자 안 점포가 가장 많은 행정동


class Competition(Base):
    """점포별 반경 300m 안 같은 소분류 다른 점포 수(14종 업종만)."""
    __tablename__ = "metric_competition"
    store_id = Column(String(30), primary_key=True)
    sub_code = Column(String(8), nullable=False, index=True)
    neighbors = Column(Integer, nullable=False)


class CompetitionSummary(Base):
    """범위(광주/구/동) x 업종별 경쟁 강도 요약과 등급."""
    __tablename__ = "metric_comp_summary"
    scope_type = Column(String(6), primary_key=True)      # city / gu / dong
    scope_code = Column(String(10), primary_key=True)     # 'GJ' / 구 코드 / 행정동코드
    sub_code = Column(String(8), primary_key=True)
    n_stores = Column(Integer, nullable=False)
    median = Column(Float)
    mean = Column(Float)
    p90 = Column(Float)
    share_ge5 = Column(Float)                             # 5개 이상 비중(0~1)
    share_zero = Column(Float)                            # 0개 비중(0~1)
    percentile = Column(Float)                            # 점포 수 기준 상대 위치(0~100)
    grade = Column(String(4))                             # 낮음 / 보통 / 높음


class Diversity(Base):
    __tablename__ = "metric_diversity"
    adong_code = Column(String(10), primary_key=True)
    n_stores = Column(Integer, nullable=False)
    n_mid = Column(Integer, nullable=False)
    entropy = Column(Float, nullable=False)               # 중분류 Shannon 엔트로피(ln)
    rank_city = Column(Integer)                           # 점포 300곳 이상 동만 순위


class LocationQuotient(Base):
    __tablename__ = "metric_lq"
    sigungu_code = Column(String(5), primary_key=True)
    sub_code = Column(String(8), primary_key=True)
    lq = Column(Float)


class StoreRoad(Base):
    """점포의 도로명(보고서의 밀집 구역 이름에 쓴다). stores 구조를 바꾸지 않으려고 따로 둔다."""
    __tablename__ = "store_road"
    store_id = Column(String(30), primary_key=True)
    road = Column(String(60))


class DongPopulation(Base):
    """행정동별 주민등록 인구(행정안전부). data/dong_population.csv에서 적재한다."""
    __tablename__ = "dong_population"
    adong_code = Column(String(10), primary_key=True)
    sigungu_code = Column(String(5), nullable=False)
    adong_name = Column(String(30), nullable=False)
    population = Column(Integer, nullable=False)
    households = Column(Integer, nullable=False)
    base_month = Column(String(7), nullable=False)        # 예: 2026-10


class DataMeta(Base):
    __tablename__ = "data_meta"
    key = Column(String(40), primary_key=True)
    value = Column(Text)


# 교체·재적재 대상 테이블(의존 순서)
DATA_TABLES = [
    "stores", "metric_store_grid", "metric_grid", "metric_competition",
    "metric_comp_summary", "metric_diversity", "metric_lq", "store_road", "dong_population",
    "data_meta",
]


# ---------------- 서비스 데이터 (재적재해도 보존) ----------------
class Lead(Base):
    """무료 신청자."""
    __tablename__ = "leads"
    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    name = Column(String(50), nullable=False)
    phone = Column(String(20))
    email = Column(String(120))
    region = Column(String(10), nullable=False, default="광주")
    sigungu_code = Column(String(5), nullable=False)      # 관심 구
    industry_level = Column(String(5), nullable=False)    # sub / large
    industry_code = Column(String(8), nullable=False)
    industry_name = Column(String(60), nullable=False)
    # 아래 3개는 2026-11-27 추가. 기존 DB에는 db.init_db가 열을 붙인다.
    adong_code = Column(String(10))                       # 관심 동(선택)
    adong_name = Column(String(30))
    access_token = Column(String(64), index=True)         # 보고서 열람 키(쿠키·링크에 싣는다)


class Payment(Base):
    """테스트 결제 기록(콘텐츠 신청). 결제 대행사와 연결되지 않으며 실제로 돈이 오가지 않는다."""
    __tablename__ = "content_payments"
    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    order_no = Column(String(24), nullable=False, unique=True, index=True)
    lead_id = Column(Integer, nullable=False, index=True)
    request_id = Column(Integer, nullable=False, index=True)   # content_requests.id
    item = Column(String(40), nullable=False)             # 홍보 게시글 제작 / 트렌드 릴스 제작
    amount = Column(Integer, nullable=False)              # 원
    method = Column(String(20), nullable=False)           # 화면에서 고른 결제 수단 이름
    status = Column(String(10), nullable=False, default="테스트 승인")


class ContentRequest(Base):
    """콘텐츠 신청 건(홍보 게시글 / 트렌드 릴스). 신청 화면은 routers/content.py."""
    __tablename__ = "content_requests"
    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    lead_id = Column(Integer, index=True)
    requester_name = Column(String(50))
    contact = Column(String(120))
    content_type = Column(String(20), nullable=False)     # 홍보 게시글 / 트렌드 릴스
    sigungu_code = Column(String(5))
    industry_name = Column(String(60))
    note = Column(Text)
    status = Column(String(10), nullable=False, default="접수")  # 결제 대기/접수/생성 중/게시 완료/실패
    blog_post_url = Column(String(500))                   # 네이버 블로그 게시 주소(게시 에이전트가 채움)
    blog_posted_at = Column(DateTime)
    # 아래 4개는 2026-11-27 추가. 기존 DB에는 db.init_db가 열을 붙인다.
    channel = Column(String(20))                          # 인스타그램 / 네이버 블로그
    store_name = Column(String(60))                       # 가게 이름
    trend_id = Column(Integer)                            # 트렌드 릴스가 따를 형식(trend_videos.id, 선택)
    amount = Column(Integer)                              # 신청할 때의 금액(원)


# ---------------- 회원과 마케팅 설정 (2026-11-27 기획 변경) ----------------
class Member(Base):
    """회원. 비밀번호는 해시만 저장한다(members.py)."""
    __tablename__ = "members"
    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    email = Column(String(120), nullable=False, unique=True, index=True)
    name = Column(String(50), nullable=False)
    password_hash = Column(String(200), nullable=False)    # Supabase로 확인하는 회원은 빈 값
    supabase_id = Column(String(40), index=True)             # Supabase Auth 사용자 ID


class MemberSession(Base):
    """로그인 상태. 쿠키(ssg_member)의 값과 맞춰 본다."""
    __tablename__ = "member_sessions"
    token = Column(String(64), primary_key=True)
    member_id = Column(Integer, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Campaign(Base):
    """마케팅 설정 1건: 지역·업종 → 플랫폼 → 사진/동영상 → 자료 올리기."""
    __tablename__ = "campaigns"
    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    member_id = Column(Integer, nullable=False, index=True)
    sigungu_code = Column(String(5), nullable=False)
    adong_code = Column(String(10))
    adong_name = Column(String(30))
    industry_code = Column(String(8), nullable=False)
    industry_name = Column(String(60), nullable=False)
    platforms = Column(String(200))                       # 쉼표로 이은 플랫폼 키(instagram,naver_blog)
    media_type = Column(String(10))                       # 사진 / 동영상
    video_source = Column(String(20))                     # 사진으로 만들기 / 직접 촬영
    status = Column(String(10), nullable=False, default="작성 중")   # 작성 중 / 자료 접수


class CampaignFile(Base):
    """마케팅 설정에 올린 사진·동영상. 파일은 data/uploads/_members/<설정 번호>/ 아래에 둔다."""
    __tablename__ = "campaign_files"
    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    campaign_id = Column(Integer, nullable=False, index=True)
    kind = Column(String(10), nullable=False)             # 사진 / 동영상
    stored_name = Column(String(80), nullable=False)      # 서버가 붙인 파일 이름(추측할 수 없게 만든다)
    original_name = Column(String(200))
    size = Column(Integer, nullable=False)                # 바이트


class StockItem(Base):
    """회원이 확인하고 저장한 재고 1줄. 한 번에 저장한 줄은 batch가 같다."""
    __tablename__ = "stock_items"
    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    member_id = Column(Integer, nullable=False, index=True)
    batch = Column(String(20), nullable=False, index=True)
    source = Column(String(10), nullable=False)          # manual(직접 입력) / photo(사진에서 읽고 확인)
    name = Column(String(40), nullable=False)
    quantity = Column(Float, nullable=False)
    unit = Column(String(10))
    expiry = Column(String(30))                          # 적힌 그대로의 사용 기한


class StockRead(Base):
    """사진 읽기(AI 호출) 기록. 하루 횟수 제한과 비용 확인에 쓴다. 사진은 저장하지 않는다."""
    __tablename__ = "stock_reads"
    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    member_id = Column(Integer, nullable=False, index=True)
    photos = Column(Integer, nullable=False)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    cost_usd = Column(Float, nullable=False, default=0.0)
