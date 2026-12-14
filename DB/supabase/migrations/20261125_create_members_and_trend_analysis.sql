-- 회원(members), 트렌드 분석(trend_analysis) 테이블 — Supabase(PostgreSQL)
-- 근거: 프로젝트현황.png (지역산업연계 데이터 분석과정)
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다.
-- 보안: 두 테이블 모두 RLS를 켜고 공개 정책을 만들지 않는다.
--       서버(service_role 키)만 접근 가능. 화면에서 직접 읽게 하려면 정책을 따로 추가한다(맨 아래 메모).

begin;

-- 공용: updated_at 자동 갱신
create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- ─────────────────────────────────────────────
-- 회원 (프로필). 로그인·비밀번호는 Supabase Auth(auth.users)가 맡는다.
-- ─────────────────────────────────────────────
create table if not exists public.members (
  id                      uuid primary key references auth.users(id) on delete cascade,
  email                   text not null unique check (email = lower(email)),
  name                    text not null,
  phone                   text,
  role                    text not null default 'user' check (role in ('user','admin')),

  -- 사업 정보 (대상: 오프라인 매장 사장님 / 타깃: 신규 창업)
  member_type             text not null default 'owner' check (member_type in ('owner','founder','other')),
  business_name           text,
  interest_region_code    text,
  interest_industry_code  text,

  -- 요금제 (상세 분석 보고서 = 유료)
  plan                    text not null default 'free' check (plan in ('free','paid')),
  plan_expires_at         timestamptz,

  -- 유입 경로 (랜딩 무료 신청 / 리드마그넷)
  signup_source           text not null default 'direct'
                          check (signup_source in ('landing_free','lead_magnet','direct','invite','admin')),

  -- 동의 기록
  terms_agreed_at         timestamptz not null,
  privacy_agreed_at       timestamptz not null,
  marketing_agreed        boolean not null default false,
  marketing_agreed_at     timestamptz,

  -- 상태/이력
  status                  text not null default 'active'
                          check (status in ('active','dormant','suspended','withdrawn')),
  last_login_at           timestamptz,
  created_at              timestamptz not null default now(),
  updated_at              timestamptz not null default now(),
  withdrawn_at            timestamptz
);

create index if not exists idx_members_status        on public.members(status);
create index if not exists idx_members_plan          on public.members(plan);
create index if not exists idx_members_signup_source on public.members(signup_source);
create index if not exists idx_members_interest      on public.members(interest_region_code, interest_industry_code);

drop trigger if exists trg_members_updated_at on public.members;
create trigger trg_members_updated_at
  before update on public.members
  for each row execute function public.set_updated_at();

alter table public.members enable row level security;

-- ─────────────────────────────────────────────
-- 트렌드 분석 (주간: 주 x 지역 x 업종 x 키워드)
-- ─────────────────────────────────────────────
create table if not exists public.trend_analysis (
  id             bigint generated always as identity primary key,

  week_start     date not null,                          -- 주 시작일(월요일)
  week_end       date not null,                          -- 주 종료일(일요일)
  region_code    text not null default 'ALL',            -- 시군구 코드, 전체면 'ALL'
  region_name    text,
  industry_code  text not null default 'ALL',            -- 업종 코드, 전체면 'ALL'
  industry_name  text,

  keyword        text not null,
  category       text check (category in ('menu','hashtag','event','interior','service','etc')),
  rank_no        integer check (rank_no >= 1),

  mention_count  integer check (mention_count >= 0),
  search_index   numeric(5,2) check (search_index between 0 and 100),   -- 상대지수
  change_rate    numeric(8,2),                                          -- 전주 대비 증감률(%)
  trend_score    numeric(8,2),
  trend_label    text check (trend_label in ('new','rising','hot','stable','declining')),

  ai_summary     text,                                   -- 트렌드 요약
  content_idea   text,                                   -- 홍보 게시글/릴스 소재 제안

  data_source    text not null,                          -- 예: naver_datalab, instagram, google_trends
  collected_at   timestamptz not null default now(),
  is_published   boolean not null default false,         -- 관리자 검수 후 공개
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),

  constraint trend_analysis_week_check check (week_end >= week_start),
  constraint trend_analysis_unique unique (week_start, region_code, industry_code, keyword, data_source)
);

create index if not exists idx_trend_week            on public.trend_analysis(week_start);
create index if not exists idx_trend_region_industry on public.trend_analysis(region_code, industry_code, week_start);
create index if not exists idx_trend_rank            on public.trend_analysis(week_start, region_code, industry_code, rank_no);

drop trigger if exists trg_trend_analysis_updated_at on public.trend_analysis;
create trigger trg_trend_analysis_updated_at
  before update on public.trend_analysis
  for each row execute function public.set_updated_at();

alter table public.trend_analysis enable row level security;

commit;

-- 메모 (나중에 화면에서 직접 읽게 할 때)
--  * members: "본인 행만 읽기/수정" 정책을 만들되 role, plan, status 컬럼은 사용자가 못 바꾸게 막는다
--    (그렇지 않으면 사용자가 스스로 admin/paid로 올릴 수 있다).
--  * trend_analysis: 로그인 사용자에게 is_published = true 인 행만 select 허용.
--
-- 롤백 (데이터가 사라지므로 먼저 백업):
--   drop table if exists public.trend_analysis;
--   drop table if exists public.members;
--   -- public.set_updated_at() 함수는 다른 테이블이 쓸 수 있으므로 남겨 둔다.
