-- [2/2] 웹사이트(FastAPI, 웹사이트/app/models.py, app/trends/models.py)가 쓰는 테이블 18개를 Supabase에 만든다.
-- 근거: docs/DB통합계획.md. 웹사이트 코드를 고치지 않고 DB 주소만 Supabase로 바꿔도 돌아가도록,
--       테이블·컬럼 이름과 타입을 웹사이트 models.py 그대로 맞췄다.
-- 선행 조건: 20261203_a_retire_old_tables.sql 을 먼저 실행해서 이름이 겹치는 옛 members, stores를 지운 뒤에 실행한다.
--            (옛 테이블이 남아 있으면 아래 안전 확인에서 멈춘다.)
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다.
-- 이 파일은 구조만 만든다. 데이터는 넣지 않는다(상가정보 등은 웹사이트의 python -m app.loader로 적재).
-- 보안: 18개 모두 RLS를 켜고 공개 정책을 만들지 않는다. 서버(웹사이트 서버의 DB 접속, n8n의 service_role 키)만 접근한다.
-- 타입 규칙: 웹사이트의 DateTime은 시간대 없는 UTC(timestamp)라 그대로 맞췄다.
--           Integer 자동 증가 번호는 identity로 만들어 웹사이트가 id 없이 넣어도 된다.

begin;

-- 안전 확인: 옛 구조의 members/stores가 남아 있으면 멈춘다(create ... if not exists가 조용히 건너뛰는 것을 막기 위해).
do $$
begin
  if to_regclass('public.members') is not null
     and not exists (select 1 from information_schema.columns
                     where table_schema='public' and table_name='members' and column_name='password_hash') then
    raise exception '옛 구조의 members가 남아 있습니다. 20261203_a_retire_old_tables.sql 을 먼저 실행하세요.';
  end if;
  if to_regclass('public.stores') is not null
     and not exists (select 1 from information_schema.columns
                     where table_schema='public' and table_name='stores' and column_name='store_id') then
    raise exception '옛 구조의 stores가 남아 있습니다. 20261203_a_retire_old_tables.sql 을 먼저 실행하세요.';
  end if;
end
$$;

-- ═════════════ 분석 데이터 (상가정보와 계산 결과. python -m app.loader 가 통째로 교체해 적재) ═════════════

-- 상가(상권)정보 점포 1행
create table if not exists public.stores (
  store_id      varchar(30) primary key,                 -- 상가업소번호
  region        varchar(10) not null,                    -- 광주 / 전남
  sigungu_code  varchar(5)  not null,
  sigungu_name  varchar(20) not null,
  adong_code    varchar(10) not null,                    -- 행정동코드
  adong_name    varchar(30) not null,
  large_code    varchar(4)  not null,
  large_name    varchar(20) not null,
  mid_code      varchar(6)  not null,
  mid_name      varchar(40) not null,
  sub_code      varchar(8)  not null,
  sub_name      varchar(60) not null,
  name          varchar(200),                            -- 상호
  branch        varchar(100),                            -- 지점명
  lat           double precision not null,
  lon           double precision not null
);
create index if not exists ix_stores_gu_cat on public.stores (sigungu_code, large_code, mid_code, sub_code);
create index if not exists ix_stores_dong   on public.stores (adong_code);

create table if not exists public.metric_store_grid (    -- 점포가 속한 250m 격자
  store_id varchar(30) primary key,
  grid_id  varchar(20) not null
);
create index if not exists ix_metric_store_grid_grid_id on public.metric_store_grid (grid_id);

create table if not exists public.metric_grid (
  grid_id    varchar(20) primary key,
  center_lat double precision not null,
  center_lon double precision not null,
  adong_code varchar(10)                                 -- 격자 안 점포가 가장 많은 행정동
);

create table if not exists public.metric_competition (   -- 점포별 반경 300m 안 같은 소분류 점포 수
  store_id  varchar(30) primary key,
  sub_code  varchar(8) not null,
  neighbors integer not null
);
create index if not exists ix_metric_competition_sub_code on public.metric_competition (sub_code);

create table if not exists public.metric_comp_summary (  -- 범위(광주/구/동) × 업종별 경쟁 강도
  scope_type varchar(6)  not null,                       -- city / gu / dong
  scope_code varchar(10) not null,                       -- 'GJ' / 구 코드 / 행정동코드
  sub_code   varchar(8)  not null,
  n_stores   integer not null,
  median     double precision,
  mean       double precision,
  p90        double precision,
  share_ge5  double precision,
  share_zero double precision,
  percentile double precision,
  grade      varchar(4),                                 -- 낮음 / 보통 / 높음
  primary key (scope_type, scope_code, sub_code)
);

create table if not exists public.metric_diversity (
  adong_code varchar(10) primary key,
  n_stores   integer not null,
  n_mid      integer not null,
  entropy    double precision not null,
  rank_city  integer
);

create table if not exists public.metric_lq (            -- 입지계수
  sigungu_code varchar(5) not null,
  sub_code     varchar(8) not null,
  lq           double precision,
  primary key (sigungu_code, sub_code)
);

create table if not exists public.store_road (           -- 점포의 도로명
  store_id varchar(30) primary key,
  road     varchar(60)
);

create table if not exists public.dong_population (      -- 행정동별 주민등록 인구(행정안전부)
  adong_code   varchar(10) primary key,
  sigungu_code varchar(5)  not null,
  adong_name   varchar(30) not null,
  population   integer not null,
  households   integer not null,
  base_month   varchar(7)  not null                      -- 예: 2026-10
);

create table if not exists public.data_meta (
  key   varchar(40) primary key,
  value text
);

-- ═════════════ 서비스 데이터 (재적재해도 보존) ═════════════

create table if not exists public.leads (                -- 무료 신청자
  id             integer generated by default as identity primary key,
  created_at     timestamp not null default (now() at time zone 'utc'),
  name           varchar(50) not null,
  phone          varchar(20),
  email          varchar(120),
  region         varchar(10) not null default '광주',
  sigungu_code   varchar(5)  not null,                   -- 관심 구
  industry_level varchar(5)  not null,                   -- sub / large
  industry_code  varchar(8)  not null,
  industry_name  varchar(60) not null,
  adong_code     varchar(10),                            -- 관심 동(선택)
  adong_name     varchar(30),
  access_token   varchar(64)                             -- 보고서 열람 키
);
create index if not exists ix_leads_access_token on public.leads (access_token);

create table if not exists public.content_requests (     -- 콘텐츠 신청(홍보 게시글 / 트렌드 릴스)
  id             integer generated by default as identity primary key,
  created_at     timestamp not null default (now() at time zone 'utc'),
  updated_at     timestamp default (now() at time zone 'utc'),
  lead_id        integer,
  requester_name varchar(50),
  contact        varchar(120),
  content_type   varchar(20) not null,
  sigungu_code   varchar(5),
  industry_name  varchar(60),
  note           text,
  status         varchar(10) not null default '접수',
  blog_post_url  varchar(500),
  blog_posted_at timestamp,
  channel        varchar(20),
  store_name     varchar(60),
  trend_id       integer,
  amount         integer
);
create index if not exists ix_content_requests_lead_id on public.content_requests (lead_id);

create table if not exists public.content_payments (     -- 테스트 결제 기록(실제 결제 아님)
  id         integer generated by default as identity primary key,
  created_at timestamp not null default (now() at time zone 'utc'),
  order_no   varchar(24) not null,
  lead_id    integer not null,
  request_id integer not null,
  item       varchar(40) not null,
  amount     integer not null,
  method     varchar(20) not null,
  status     varchar(10) not null default '테스트 승인'
);
create unique index if not exists ix_content_payments_order_no   on public.content_payments (order_no);
create index        if not exists ix_content_payments_lead_id    on public.content_payments (lead_id);
create index        if not exists ix_content_payments_request_id on public.content_payments (request_id);

create table if not exists public.members (              -- 회원. 비밀번호는 해시만(Supabase Auth 회원은 빈 값)
  id            integer generated by default as identity primary key,
  created_at    timestamp not null default (now() at time zone 'utc'),
  email         varchar(120) not null,
  name          varchar(50)  not null,
  password_hash varchar(200) not null,
  supabase_id   varchar(40)                              -- Supabase Auth 사용자 ID
);
create unique index if not exists ix_members_email       on public.members (email);
create index        if not exists ix_members_supabase_id on public.members (supabase_id);

create table if not exists public.member_sessions (      -- 로그인 상태
  token      varchar(64) primary key,
  member_id  integer not null,
  created_at timestamp not null default (now() at time zone 'utc')
);
create index if not exists ix_member_sessions_member_id on public.member_sessions (member_id);

create table if not exists public.campaigns (            -- 마케팅 설정 1건
  id            integer generated by default as identity primary key,
  created_at    timestamp not null default (now() at time zone 'utc'),
  member_id     integer not null,
  sigungu_code  varchar(5)  not null,
  adong_code    varchar(10),
  adong_name    varchar(30),
  industry_code varchar(8)  not null,
  industry_name varchar(60) not null,
  platforms     varchar(200),                            -- 쉼표로 이은 플랫폼 키(instagram,naver_blog)
  media_type    varchar(10),                             -- 사진 / 동영상
  video_source  varchar(20),                             -- 사진으로 만들기 / 직접 촬영
  status        varchar(10) not null default '작성 중'
);
create index if not exists ix_campaigns_member_id on public.campaigns (member_id);

create table if not exists public.campaign_files (       -- 마케팅 설정에 올린 사진·동영상(파일은 서버 폴더, 여기에는 이름만)
  id            integer generated by default as identity primary key,
  created_at    timestamp not null default (now() at time zone 'utc'),
  campaign_id   integer not null,
  kind          varchar(10) not null,
  stored_name   varchar(80) not null,
  original_name varchar(200),
  size          integer not null
);
create index if not exists ix_campaign_files_campaign_id on public.campaign_files (campaign_id);

-- ═════════════ 트렌드 영상 (app/trends/models.py) ═════════════

create table if not exists public.trend_videos (
  id             integer generated by default as identity primary key,
  url            varchar(500) not null,
  platform       varchar(12)  not null,                  -- youtube / tiktok / instagram
  kind           varchar(10)  not null,                  -- shorts / video / reel / post
  video_id       varchar(60)  not null,
  title          varchar(200),
  thumbnail_url  varchar(500),                           -- 주소만 저장. 이미지 파일은 복사하지 않음
  meta_source    varchar(10)  not null default 'oembed',
  field          varchar(20),                            -- 패션 / 여행 / 챌린지 / 음식 / 밈 ...
  rank           integer,
  embed_url      varchar(500),
  embeddable     integer not null default 1,
  analysis_json  text,
  analysis_model varchar(60),
  analysis_at    timestamp,
  created_at     timestamp not null default (now() at time zone 'utc'),
  fetched_at     timestamp,
  constraint uq_trend_platform_video unique (platform, video_id)
);

-- ═════════════ 보안: 18개 모두 RLS 켬, 공개 정책 없음 ═════════════
alter table public.stores              enable row level security;
alter table public.metric_store_grid   enable row level security;
alter table public.metric_grid         enable row level security;
alter table public.metric_competition  enable row level security;
alter table public.metric_comp_summary enable row level security;
alter table public.metric_diversity    enable row level security;
alter table public.metric_lq           enable row level security;
alter table public.store_road          enable row level security;
alter table public.dong_population     enable row level security;
alter table public.data_meta           enable row level security;
alter table public.leads               enable row level security;
alter table public.content_requests    enable row level security;
alter table public.content_payments    enable row level security;
alter table public.members             enable row level security;
alter table public.member_sessions     enable row level security;
alter table public.campaigns           enable row level security;
alter table public.campaign_files      enable row level security;
alter table public.trend_videos        enable row level security;

commit;

-- ─────────────────────────────────────────────
-- 되돌리기(필요할 때만, 데이터가 있으면 함께 사라진다):
--   drop table if exists public.stores, public.metric_store_grid, public.metric_grid, public.metric_competition,
--     public.metric_comp_summary, public.metric_diversity, public.metric_lq, public.store_road, public.dong_population,
--     public.data_meta, public.leads, public.content_requests, public.content_payments, public.members,
--     public.member_sessions, public.campaigns, public.campaign_files, public.trend_videos;
-- ─────────────────────────────────────────────
