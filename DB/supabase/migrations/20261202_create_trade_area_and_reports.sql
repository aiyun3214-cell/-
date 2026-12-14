-- [보류 · 실행하지 마세요] 2026-12-02 DB 통합 결정으로 보류. 웹사이트가 보고서를 실시간 계산하고 members 구조도 바뀝니다. docs/DB통합계획.md 7절 참고.
-- 상권분석보고서용 테이블 2개 — Supabase(PostgreSQL)
--   trade_area_analysis(상권 분석 집계): 분기 기준 지역 × 업종별 영업 중 상가업소 수
--   reports(분석 보고서): 회원이 요청한 보고서 1건과 생성 결과(n8n이 채움)
-- 근거: docs/DB설계서.md 3.11~3.12절, 8.7절. 데이터 출처는 소상공인시장진흥공단 상가(상권)정보
--       (공공데이터포털 오픈API 15012005 / 파일데이터 15083033, 이용허락범위 제한 없음).
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다.
-- 선행 조건: 20261125_create_members_and_trend_analysis.sql, 20261125_create_landing_tables.sql 이 먼저 적용되어
--            있어야 한다 (members, stores 테이블, set_updated_at() 함수를 쓴다).
-- 이 파일은 테이블과 컬럼만 만든다. 데이터는 넣지 않는다(n8n 흐름은 따로).
-- 보안: 두 테이블 모두 RLS를 켜고 공개 정책을 만들지 않는다. n8n·서버(service_role 키)만 접근 가능.
-- 개인정보: 개별 상가업소(상호·주소)는 저장하지 않는다. 지역×업종 집계값만 저장한다.
--           보고서 안의 경쟁 업소 목록은 보고서를 만들 때 조회해 content(jsonb)에 그 시점의 값으로 담는다.

begin;

-- ─────────────────────────────────────────────
-- 상권 분석 집계. 한 행 = 기준월 × 지역 × 업종 한 칸의 영업 중 상가업소 수.
-- 전분기와 비교한 증감은 행 두 개를 빼서 계산한다(저장하지 않는다).
-- ─────────────────────────────────────────────
create table if not exists public.trade_area_analysis (
  id              bigint generated always as identity primary key,

  stdr_ym         text not null check (stdr_ym ~ '^[0-9]{6}$'),   -- 데이터 기준월 YYYYMM (API 응답의 stdrYm)

  region_level    text not null check (region_level in ('sido','sigungu','adong')),
  region_code     text not null,                                   -- 시도 ctprvnCd / 시군구 signguCd / 행정동 adongCd
  region_name     text,

  industry_level  text not null check (industry_level in ('large','medium','small')),   -- 대 10개 / 중 75개 / 소 247개
  industry_code   text not null,                                   -- indsLclsCd(2자리) / indsMclsCd(4자리) / indsSclsCd(6자리)
  industry_name   text,

  store_count     integer not null check (store_count >= 0),       -- 영업 중 상가업소 수

  data_source     text not null default 'semas_api'
                  check (data_source in ('semas_api','semas_file')),   -- 오픈API(실시간) / 파일데이터(분기 CSV)
  collected_at    timestamptz not null default now(),

  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),

  constraint trade_area_analysis_unique
    unique (stdr_ym, region_level, region_code, industry_level, industry_code, data_source)
);

create index if not exists idx_trade_area_region_industry on public.trade_area_analysis(region_code, industry_code, stdr_ym desc);
create index if not exists idx_trade_area_stdr            on public.trade_area_analysis(stdr_ym);

drop trigger if exists trg_trade_area_analysis_updated_at on public.trade_area_analysis;
create trigger trg_trade_area_analysis_updated_at
  before update on public.trade_area_analysis
  for each row execute function public.set_updated_at();

alter table public.trade_area_analysis enable row level security;

-- ─────────────────────────────────────────────
-- 분석 보고서. 한 행 = 회원이 요청한 보고서 1건.
-- 서버가 status = 'queued'로 행을 만들면 n8n이 데이터를 모아 보고서를 쓰고 status를 바꾼다.
-- PDF 같은 파일은 Storage에 두고 경로만 저장한다.
-- ─────────────────────────────────────────────
create table if not exists public.reports (
  id              uuid primary key default gen_random_uuid(),
  member_id       uuid not null references public.members(id) on delete cascade,
  store_id        uuid references public.stores(id) on delete set null,   -- 가게 기준 요청이면 가게. 가게가 지워져도 보고서는 남긴다

  report_type     text not null default 'trade_area' check (report_type in ('trade_area')),
  report_level    text not null default 'summary' check (report_level in ('summary','detail')),   -- 요약(무료) / 상세(유료)

  region_code     text not null,                                   -- 분석 지역 코드 (시군구·행정동)
  industry_code   text not null,                                   -- 분석 업종 코드 (대·중·소)
  radius_m        integer check (radius_m between 1 and 2000),     -- 가게 중심 반경 분석이면 미터 (API 한도 2000)
  data_stdr_ym    text check (data_stdr_ym is null or data_stdr_ym ~ '^[0-9]{6}$'),   -- 보고서에 쓴 상가 데이터 기준월

  title           text,
  summary         text,                                            -- 한두 문단 요약 (화면 목록·메일용)
  content         jsonb not null default '{}'::jsonb,              -- 섹션별 본문·표·경쟁 업소 목록(생성 시점의 값)
  file_path       text,                                            -- 완성 PDF 경로 (Storage)

  status          text not null default 'queued'
                  check (status in ('queued','generating','ready','failed')),
  error_message   text,                                            -- 실패 이유 (n8n이 기록)
  ai_model        text,                                            -- 본문을 쓴 AI 모델 이름
  generated_at    timestamptz,                                     -- 생성 완료 시각

  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),

  constraint reports_content_is_object check (jsonb_typeof(content) = 'object')
);

create index if not exists idx_reports_member on public.reports(member_id, created_at desc);
create index if not exists idx_reports_status on public.reports(status, created_at);
create index if not exists idx_reports_store  on public.reports(store_id);

drop trigger if exists trg_reports_updated_at on public.reports;
create trigger trg_reports_updated_at
  before update on public.reports
  for each row execute function public.set_updated_at();

alter table public.reports enable row level security;

commit;

-- ─────────────────────────────────────────────
-- 되돌리기(필요할 때만, 데이터가 있으면 함께 사라진다):
--   drop table if exists public.reports;
--   drop table if exists public.trade_area_analysis;
-- ─────────────────────────────────────────────
