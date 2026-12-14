-- [2/2] 행정동별 유동인구 테이블 1개 — Supabase(PostgreSQL)
--   dong_floating_population: 소상공인365 빅데이터 > 통계 > 지역별 유동인구현황(행정동 기준, 통신사 제공)의 월 값
-- 근거: 팀이 받아 온 data/광주_동별_유동인구.xlsx (광주 5개 구 96개 동, 2026-09 한 달). 2026-12-02 조회.
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다.
-- 이 파일은 테이블과 컬럼만 만든다. 데이터는 data/load_to_supabase.py 가 넣는다.
-- 키: (행정동 코드 8자리, 기준월). 파일에는 구·동 이름만 있어서, 행정동 코드는 dong_population의 (구, 동 이름)으로 찾아 붙인다.
-- 값의 성격: 파일의 "유동인구수"는 통신사 추정치이며, 남녀·연령 합이 총합과 ±1~2명 다를 수 있다(원본의 반올림).
--   그래서 합계 검사 제약은 걸지 않는다. 연령은 10대~60대 이상 6구간이고 10세 미만은 없다.
-- 주민등록 인구(dong_population·dong_population_age)는 거주지 기준이고 이 표는 머무는 사람 기준이라 값이 다르다. 섞어 쓰지 않는다.
-- 업소수(store_count)는 소상공인365 집계라 stores 점포 수와 다르다(예: 충장동 3,485 / 3,388).
-- 이용 조건: 소상공인365 빅데이터의 저장·재가공·재배포 허용 범위는 확인하지 못했다. 발표·시험 단계에서는 쓰되 서비스 공개 전에 확인한다.
-- 보안: RLS를 켜고 공개 정책을 만들지 않는다. 서버·스크립트(service_role 키)만 접근한다.

begin;

create table if not exists public.dong_floating_population (
  adong_code      varchar(10) not null,                   -- 행정동 코드 8자리(상가정보와 같은 코드)
  base_month      varchar(7)  not null,                   -- 기준 연월 (예: 2026-09)
  sigungu_code    varchar(5)  not null,
  adong_name      varchar(30) not null,

  floating_total  integer not null,                       -- 유동인구수(해당 월, 통신사 추정)
  store_count     integer,                                -- 소상공인365가 센 업소수
  male            integer not null,
  female          integer not null,

  age_10s         integer not null,                       -- 연령대별 유동인구. 10대
  age_20s         integer not null,
  age_30s         integer not null,
  age_40s         integer not null,
  age_50s         integer not null,
  age_60_up       integer not null,                       -- 60대 이상

  source          varchar(80) not null default '소상공인365 빅데이터 지역별 유동인구현황',
  loaded_at       timestamp not null default (now() at time zone 'utc'),

  primary key (adong_code, base_month)
);

create index if not exists ix_dong_floating_population_gu on public.dong_floating_population (base_month, sigungu_code);

alter table public.dong_floating_population enable row level security;

commit;

-- ─────────────────────────────────────────────
-- 되돌리기(필요할 때만, 데이터가 있으면 함께 사라진다):
--   drop table if exists public.dong_floating_population;
-- ─────────────────────────────────────────────
