-- 사업체·종사자(동 단위)와 폐업자(구 단위) 통계 표 2개 — Supabase(PostgreSQL)
--   dong_business_stats : 행정동 × 연도 × 산업별 사업체수·종사자수 (KOSIS 산업별 동별 사업체수 및 종사자수, 2020~2024)
--   gu_closure_stats    : 구 × 연도 폐업자 수 (KOSIS 폐업자 현황(시·군·구), 2023~2025, 연 단위)
-- 근거: 팀이 받아 온 data/산업별*_사업체수_및_종사자수_*.csv 5개와 data/9.8.16__폐업자_현황_*.csv. 2026-12-02 확인.
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다.
-- 이 파일은 표와 컬럼만 만든다. 데이터는 data/load_business_stats.py --apply 가 넣는다(적재 전에 값을 검증한다).
-- 값의 성격
--   - 사업체: 연말 기준 사업체수. 종사자수는 낮에 그곳에서 일하는 사람(직장인구의 대용). 주민등록 인구(거주지)와 다르다.
--   - 폐업자: 연간 합계, 모든 업종, 구 단위. 폐업률이 아니다(분모 없음). 동·업종별 폐업은 없다.
--   - 남구는 2024년 사업체 자료가 없다(2020~2023). 값이 비어 있는 이유는 flag에 적는다('X' 비밀보장). '-'(해당 없음)인 행은 넣지 않는다.
--   - 행정동 개편 때문에 동별 증감이 왜곡될 수 있다: 남구 진월동은 2021년에 효덕동에서 분동(2020년 효덕동 값에 진월동 지역이 포함됨),
--     북구 중흥2동·3동은 2024년에 중흥동으로 통합(2023년까지는 합산해 중흥동으로 넣음), 북구 건국동·양산동은 합계가 거의 같아 경계 조정이 의심된다.
--     확인된 개편은 note에 적었다. 동별 추세는 개편이 없는 구간으로 보거나 구 단위로 본다.
-- 이용 조건: KOSIS 자료의 저장·재가공·공개 허용 범위는 확인하지 못했다. 서비스 공개 전에 확인한다.
-- 보안: RLS를 켜고 공개 정책을 만들지 않는다. 서버·스크립트(service_role 키)만 접근한다.

begin;

create table if not exists public.dong_business_stats (
  adong_code                 varchar(10) not null,           -- 행정동 코드 8자리(상가정보와 같은 코드)
  year                       integer     not null,           -- 기준 연도(연말 기준)
  industry                   varchar(60) not null,           -- 산업 대분류 이름. '합계' 포함
  establishments             integer,                        -- 사업체수(개)
  workers                    integer,                        -- 종사자수(명)
  workers_male               integer,                        -- 남자 종사자수. '합계' 산업에만 있음
  workers_female             integer,                        -- 여자 종사자수. '합계' 산업에만 있음
  female_ceo_establishments  integer,                        -- 여성 대표자 사업체수. '합계' 산업에만 있음
  flag                       varchar(2),                     -- 값이 비어 있는 이유: 'X' 비밀보장
  note                       varchar(120),                   -- 행정동 개편 등 해석 메모
  source                     varchar(80) not null default 'KOSIS 산업별 동별 사업체수 및 종사자수',
  loaded_at                  timestamp   not null default (now() at time zone 'utc'),
  primary key (adong_code, year, industry)
);

create index if not exists ix_dong_business_stats_year_industry on public.dong_business_stats (year, industry);

create table if not exists public.gu_closure_stats (
  sigungu_code          varchar(5) not null,                 -- 구 코드(광주 5개 구)
  year                  integer    not null,                 -- 연도(연간 합계)
  closed_total          integer    not null,                 -- 폐업자 수 총계
  closed_corp           integer    not null,                 -- 법인
  closed_indiv          integer    not null,                 -- 개인사업자 소계
  closed_indiv_general  integer    not null,                 -- 개인 일반사업자
  closed_indiv_simple   integer    not null,                 -- 개인 간이사업자
  closed_indiv_exempt   integer    not null,                 -- 개인 면세사업자
  source                varchar(80) not null default 'KOSIS 폐업자 현황(시·군·구)',
  loaded_at             timestamp  not null default (now() at time zone 'utc'),
  primary key (sigungu_code, year),
  constraint gu_closure_stats_total_check check (closed_total = closed_corp + closed_indiv),
  constraint gu_closure_stats_indiv_check check (closed_indiv = closed_indiv_general + closed_indiv_simple + closed_indiv_exempt)
);

alter table public.dong_business_stats enable row level security;
alter table public.gu_closure_stats    enable row level security;

commit;

-- ─────────────────────────────────────────────
-- 되돌리기(필요할 때만, 데이터가 있으면 함께 사라진다):
--   drop table if exists public.dong_business_stats, public.gu_closure_stats;
-- ─────────────────────────────────────────────
