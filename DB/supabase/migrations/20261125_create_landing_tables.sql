-- 랜딩페이지용 테이블 6개 — Supabase(PostgreSQL)
--   stores(가게), trend_formats(뜨는 영상 형식), inquiries(도입 문의),
--   reel_projects(릴스 제작 요청), reel_cuts(콘티 컷), reel_versions(완성·수정본)
-- 근거: sosunggongin_landing.html (랜딩페이지) + 프로젝트현황.png. 자세한 이유는 docs/DB설계서.md 3.3~3.8절.
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다.
-- 선행 조건: 20261125_create_members_and_trend_analysis.sql 이 먼저 적용되어 있어야 한다
--            (members 테이블, set_updated_at() 함수를 쓴다).
-- 보안: 여섯 테이블 모두 RLS를 켜고 공개 정책을 만들지 않는다. 서버(service_role 키)만 접근 가능.
-- 저작권: 트렌드 영상은 파일을 저장하지 않는다. 링크(source_url)와 썸네일 주소(thumbnail_url)만 둔다.

begin;

-- ─────────────────────────────────────────────
-- 가게. 랜딩 1단계 "가게 정보 연결". 회원 1명이 가게를 여러 개 가질 수 있다.
-- 사진·영상 같은 파일은 Supabase Storage에 두고 여기에는 경로만 저장한다.
-- ─────────────────────────────────────────────
create table if not exists public.stores (
  id             uuid primary key default gen_random_uuid(),
  member_id      uuid not null references public.members(id) on delete cascade,

  name           text not null,
  industry       text not null default 'restaurant'
                 check (industry in ('restaurant','cafe','bakery','pub','other')),
  region_code    text,                                    -- members.interest_region_code 와 같은 체계
  address        text,

  menus          jsonb not null default '[]'::jsonb,      -- [{"name":"순대국밥","price":9000}, ...]
  strengths      text,                                    -- 강점 (예: 20년 같은 육수)
  tone           text,                                    -- 말투 (예: 정겹게)
  business_hours text,
  sns_accounts   jsonb not null default '{}'::jsonb,      -- {"instagram":"@...", "blog":"..."}
  photo_paths    text[] not null default '{}',            -- Storage 경로

  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),

  constraint stores_menus_is_array    check (jsonb_typeof(menus) = 'array'),
  constraint stores_sns_is_object     check (jsonb_typeof(sns_accounts) = 'object')
);

create index if not exists idx_stores_member on public.stores(member_id);
create index if not exists idx_stores_region_industry on public.stores(region_code, industry);

drop trigger if exists trg_stores_updated_at on public.stores;
create trigger trg_stores_updated_at
  before update on public.stores
  for each row execute function public.set_updated_at();

alter table public.stores enable row level security;

-- ─────────────────────────────────────────────
-- 뜨는 영상 형식. 랜딩 "트렌드 랭킹"의 한 줄 = 이 테이블의 한 행.
-- trend_analysis(키워드 지표)와 단위가 달라서 따로 둔다.
-- ─────────────────────────────────────────────
create table if not exists public.trend_formats (
  id               bigint generated always as identity primary key,

  week_start       date not null,                         -- 주 시작일(월요일). "[N]주차"는 이 값에서 계산
  rank_no          integer check (rank_no >= 1),
  prev_rank_no     integer check (prev_rank_no >= 1),     -- 지난주 순위. 비어 있으면 화면에서 NEW 표시

  platform         text not null check (platform in ('reels','shorts')),
  field_category   text not null
                   check (field_category in ('fashion','travel','challenge_meme','food')),
  format_name      text not null,                         -- 예: 전·후 전환 + 비트 컷

  source_url       text not null check (source_url ~* '^https?://'),
  thumbnail_url    text check (thumbnail_url is null or thumbnail_url ~* '^https?://'),
  view_count       bigint check (view_count >= 0),
  like_count       bigint check (like_count >= 0),
  comment_count    bigint check (comment_count >= 0),

  -- 형식 분석 5가지: {"hook":"","cut_rhythm":"","transition":"","composition":"","caption_style":""}
  format_analysis  jsonb not null default '{}'::jsonb,
  trend_score      numeric(8,2),

  data_source      text not null
                   check (data_source in ('youtube_shorts','instagram_reels','curated')),
  curated_by       uuid references public.members(id) on delete set null,   -- 팀 큐레이션이면 입력한 사람
  collected_at     timestamptz not null default now(),
  is_published     boolean not null default false,        -- 관리자 검수 후 공개
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),

  constraint trend_formats_analysis_is_object check (jsonb_typeof(format_analysis) = 'object'),
  constraint trend_formats_unique unique (week_start, platform, source_url)
);

create index if not exists idx_trend_formats_rank
  on public.trend_formats(week_start, field_category, rank_no);
create index if not exists idx_trend_formats_published
  on public.trend_formats(is_published, week_start);

drop trigger if exists trg_trend_formats_updated_at on public.trend_formats;
create trigger trg_trend_formats_updated_at
  before update on public.trend_formats
  for each row execute function public.set_updated_at();

alter table public.trend_formats enable row level security;

-- ─────────────────────────────────────────────
-- 도입 문의. 랜딩의 "도입 문의" 버튼으로 들어온 문의. 로그인 전 사용자도 보내므로 members와 별개.
-- ─────────────────────────────────────────────
create table if not exists public.inquiries (
  id                  bigint generated always as identity primary key,

  name                text not null,
  contact             text not null,                      -- 전화번호 또는 이메일
  business_name       text,
  message             text,

  source              text not null default 'landing'
                      check (source in ('landing','admin','other')),
  status              text not null default 'new'
                      check (status in ('new','contacted','done','spam')),
  consent_agreed_at   timestamptz not null,               -- 개인정보 수집·이용 동의 시각

  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

create index if not exists idx_inquiries_status on public.inquiries(status, created_at desc);

drop trigger if exists trg_inquiries_updated_at on public.inquiries;
create trigger trg_inquiries_updated_at
  before update on public.inquiries
  for each row execute function public.set_updated_at();

alter table public.inquiries enable row level security;

-- ─────────────────────────────────────────────
-- 릴스 제작 요청. 랜딩 2~3단계: 사장님이 형식을 고르고 원하는 장면을 적은 기록.
-- "내 릴스 [N]"과 무료 사용 횟수 제한은 이 테이블의 행 수로 센다.
-- ─────────────────────────────────────────────
create table if not exists public.reel_projects (
  id                uuid primary key default gen_random_uuid(),
  member_id         uuid not null references public.members(id) on delete cascade,
  store_id          uuid not null references public.stores(id) on delete cascade,
  format_id         bigint references public.trend_formats(id) on delete set null,  -- 고른 영상 형식. 랭킹에서 지워져도 제작 기록은 남김

  desired_scene     text,                                 -- 사장님이 적은 원하는 장면
  generated_prompt  text,                                 -- AI가 만든 "우리 가게용 프롬프트"
  status            text not null default 'draft'
                    check (status in ('draft','storyboard_ready','editing','preview_ready','completed','failed')),

  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);

create index if not exists idx_reel_projects_member on public.reel_projects(member_id, created_at desc);
create index if not exists idx_reel_projects_store  on public.reel_projects(store_id);
create index if not exists idx_reel_projects_format on public.reel_projects(format_id);

drop trigger if exists trg_reel_projects_updated_at on public.reel_projects;
create trigger trg_reel_projects_updated_at
  before update on public.reel_projects
  for each row execute function public.set_updated_at();

alter table public.reel_projects enable row level security;

-- ─────────────────────────────────────────────
-- 콘티 컷. AI가 만든 "컷별 길이와 자막이 담긴 콘티". 한 릴스에 컷이 여러 개.
-- ─────────────────────────────────────────────
create table if not exists public.reel_cuts (
  id            bigint generated always as identity primary key,
  project_id    uuid not null references public.reel_projects(id) on delete cascade,

  cut_no        integer not null check (cut_no >= 1),
  duration_sec  numeric(5,2) not null check (duration_sec > 0),
  scene_desc    text,                                     -- 이 컷에서 보여 줄 장면
  caption       text,                                     -- 자막
  photo_path    text,                                     -- 쓸 가게 사진의 Storage 경로

  constraint reel_cuts_unique unique (project_id, cut_no)
);

alter table public.reel_cuts enable row level security;

-- ─────────────────────────────────────────────
-- 완성·수정본. 랜딩 4단계: 미리보기 → 수정 요청 → 내려받기. 수정할 때마다 버전이 쌓인다.
-- 영상 파일은 Supabase Storage에 두고 경로만 저장한다.
-- ─────────────────────────────────────────────
create table if not exists public.reel_versions (
  id                bigint generated always as identity primary key,
  project_id        uuid not null references public.reel_projects(id) on delete cascade,

  version_no        integer not null check (version_no >= 1),
  revision_request  text,                                 -- 사장님의 수정 요청 (첫 버전은 비움)
  video_path        text,                                 -- 완성 영상의 Storage 경로. 렌더링 중이면 비어 있음
  status            text not null default 'rendering'
                    check (status in ('rendering','ready','failed')),

  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),

  constraint reel_versions_unique unique (project_id, version_no)
);

drop trigger if exists trg_reel_versions_updated_at on public.reel_versions;
create trigger trg_reel_versions_updated_at
  before update on public.reel_versions
  for each row execute function public.set_updated_at();

alter table public.reel_versions enable row level security;

commit;

-- 메모 (나중에 화면에서 직접 쓰고 읽게 할 때)
--  * stores: "member_id = 본인 id" 인 행만 읽기/쓰기. member_id를 다른 사람 것으로 바꾸지 못하게 막는다.
--  * trend_formats: 로그인 사용자에게 is_published = true 인 행만 select 허용. 쓰기는 서버만.
--  * inquiries: 랜딩 폼이 직접 넣게 하려면 insert 전용 정책이 필요하지만, 스팸이 들어올 수 있다.
--    서버(API)를 거쳐 service_role로 넣는 방식을 권장. 읽기는 관리자만.
--  * reel_projects: "member_id = 본인 id" 인 행만. 그리고 store_id가 본인 가게인지 서버(또는 정책)에서 반드시 확인한다
--    (지금 DB 제약만으로는 다른 사람의 store_id를 넣는 것을 막지 못한다).
--    reel_cuts, reel_versions: 부모 reel_projects가 본인 것일 때만 읽기/쓰기.
--
-- 롤백 (데이터가 사라지므로 먼저 백업):
--   drop table if exists public.reel_versions;
--   drop table if exists public.reel_cuts;
--   drop table if exists public.reel_projects;
--   drop table if exists public.inquiries;
--   drop table if exists public.trend_formats;
--   drop table if exists public.stores;
