-- [3/3] 행정동별 성별·연령별 인구 테이블 1개 — Supabase(PostgreSQL)
--   dong_population_age: 행정안전부 행정동 성별·연령별 주민등록 인구현황(공공데이터포털 15097972)을 10세 단위로 묶어 저장
-- 근거: docs/DB통합계획.md 6절, n8n/README.md. n8n 워크플로 "인구 월간 갱신"이 매달 이 표에 넣는다.
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다.
-- 선행 조건: 20261203_b_create_web_app_tables.sql 까지 적용되어 있어야 한다(필수는 아니지만 같은 DB 통합의 일부).
-- 이 파일은 테이블과 컬럼만 만든다. 데이터는 n8n이 넣는다.
-- 웹사이트의 dong_population(총인구·세대수)과 따로 둔다: 이 API에는 세대수가 없고, 웹사이트의 loader는
--   dong_population만 통째로 교체하므로 이 표는 loader 때문에 지워지지 않는다.
-- 키: 행정동 코드 8자리(상가정보와 같은 코드). API의 10자리 행정기관코드 앞 8자리다.
-- 보안: RLS를 켜고 공개 정책을 만들지 않는다. n8n(service_role 키)과 서버만 접근한다.

begin;

create table if not exists public.dong_population_age (
  adong_code    varchar(10) not null,                   -- 행정동 코드 8자리
  base_month    varchar(7)  not null,                   -- 인구 기준 연월 (예: 2026-10)
  sigungu_code  varchar(5)  not null,
  adong_name    varchar(30) not null,

  total         integer not null,                       -- 총인구
  male          integer not null,
  female        integer not null,

  age_00_09     integer not null,                       -- 연령대별 인구(남녀 합). 0~9세
  age_10_19     integer not null,
  age_20_29     integer not null,
  age_30_39     integer not null,
  age_40_49     integer not null,
  age_50_59     integer not null,
  age_60_69     integer not null,
  age_70_79     integer not null,
  age_80_89     integer not null,
  age_90_up     integer not null,                       -- 90세 이상

  age_sex       jsonb not null default '{}'::jsonb,     -- 남녀 구분: {"m":[10개],"f":[10개]} (순서는 위 연령대와 같음)
  loaded_at     timestamp not null default (now() at time zone 'utc'),

  primary key (adong_code, base_month),
  constraint dong_population_age_sex_is_object check (jsonb_typeof(age_sex) = 'object'),
  constraint dong_population_age_sum_check check (
    age_00_09 + age_10_19 + age_20_29 + age_30_39 + age_40_49 + age_50_59 + age_60_69 + age_70_79 + age_80_89 + age_90_up = total
  )
);

create index if not exists ix_dong_population_age_gu on public.dong_population_age (base_month, sigungu_code);

alter table public.dong_population_age enable row level security;

commit;

-- ─────────────────────────────────────────────
-- 되돌리기(필요할 때만, 데이터가 있으면 함께 사라진다):
--   drop table if exists public.dong_population_age;
-- ─────────────────────────────────────────────
