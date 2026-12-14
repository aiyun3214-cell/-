-- n8n 자동화 3종이 채우는 표 — Supabase(PostgreSQL)
--   analysis_reports  : 상권분석보고서(행정동 × 업종 × 기준월). 상권분석 자동화가 DB의 표를 읽고 OpenAI가 해설을 붙여 저장한다.
--   sns_keyword_stats : 업종·트렌드 키워드별 SNS(네이버 블로그·인스타그램) 게시물 수. 업종은 2주마다, 트렌드는 매주.
--   sns_trend_posts   : 그 기간 반응이 많았던 게시물(주제별 상위 20건). 게시글 쓸 때 참고하는 근거 자료.
--   content_references: 게시글 만들 때 참고하는 자료(트렌드 요약, 자주 쓰는 해시태그, 작성 아이디어). OpenAI가 위 게시물을 읽고 쓴다.
--   video_trend_reports: 유튜브 쇼츠·인스타그램 릴스 트렌드 분석(OpenAI). 영상 목록은 기존 trend_videos 표에 저장한다.
--   trend_videos(기존) : 조회수·좋아요·길이 등 칸 7개를 더한다.
-- 근거: 데이터 수집기(https://sns-data-collector.vercel.app)가 쓰는 SOMETREND 문서 검색(GetKeywordDocuments) 응답, YouTube Data API v3.
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다.
-- 값의 성격
--   - analysis_reports 본문은 규칙으로 만들고 ai_commentary 만 LLM이 쓴다(통계에 없는 숫자가 있으면 버림).
--   - sns_* 는 키워드 검색 결과라 광고·무관한 글이 섞일 수 있다. 반응 수는 수집 시점 값이다.
--   - 작성자 이름·계정 아이디는 저장하지 않는다. 본문은 앞 500자만, 원문은 url 로 찾아간다.
--   - topic_type: 'industry'(업종, topic_key = 세부 업종 코드) / 'trend'(트렌드, topic_key = 검색한 말, 예: 치이카와)
--   - 인스타그램은 영상 게시물 여부(is_video)만 알 수 있어 릴스로 단정하지 못한다. 유튜브 쇼츠는 길이 60초 이하로 고른다.
-- 이용 조건: 수집기 API(qt.some.co.kr), YouTube API, 게시물·영상 내용의 저장·재가공·공개 허용 범위는 확인하지 못했다. 서비스 공개 전에 확인한다.
-- 보안: RLS를 켜고 공개 정책을 만들지 않는다. 서버·n8n(service_role 키)만 접근한다.

begin;

do $$
begin
  if to_regclass('public.trend_videos') is null then
    raise exception 'trend_videos 표가 없습니다. 20261203_b_create_web_app_tables.sql 을 먼저 실행하세요.';
  end if;
end $$;

create table if not exists public.analysis_reports (
  adong_code    varchar(10)  not null,                       -- 행정동 코드 8자리
  sub_code      varchar(8)   not null,                       -- 세부 업종 코드(14개)
  base_month    varchar(7)   not null,                       -- 상가 자료 기준월 'YYYY-MM'(data_meta.base_month)
  sigungu_code  varchar(5)   not null,                       -- 구 코드
  adong_name    varchar(30)  not null,                       -- 행정동 이름
  sub_name      varchar(60)  not null,                       -- 세부 업종 이름(예: 카페)
  n_stores      integer      not null,                       -- 그 동에 있는 그 업종 점포 수
  grade         varchar(4),                                  -- 경쟁 강도 등급: 낮음·보통·높음
  percentile    double precision,                            -- 경쟁 강도 백분위(0~100)
  summary       varchar(400) not null,                       -- 한눈에 보는 요약
  report_md     text         not null,                       -- 보고서 전문(마크다운)
  metrics       jsonb        not null,                       -- 보고서에 쓴 숫자 전부
  ai_commentary text,                                        -- LLM(OpenAI)이 통계를 바탕으로 쓴 해설과 제안. 못 만들었으면 비움
  llm_model     varchar(40),                                 -- 해설을 쓴 모델 이름
  generator     varchar(40)  not null default 'n8n-rule-v1', -- 만든 방법과 버전
  generated_at  timestamp    not null default (now() at time zone 'utc'),
  primary key (adong_code, sub_code, base_month)
);
create index if not exists ix_analysis_reports_sub_grade on public.analysis_reports (sub_code, grade);
create index if not exists ix_analysis_reports_gu on public.analysis_reports (sigungu_code, sub_code);

create table if not exists public.sns_keyword_stats (
  period_end   varchar(10)  not null,                        -- 수집 기간의 마지막 날 'YYYY-MM-DD'
  period_days  integer      not null,                        -- 수집 기간 일수(업종 14, 트렌드 7)
  source       varchar(12)  not null,                        -- 'naver_blog' 또는 'insta'
  topic_type   varchar(10)  not null,                        -- 'industry' 또는 'trend'
  topic_key    varchar(60)  not null,                        -- 업종 코드 또는 트렌드 말
  topic_label  varchar(60)  not null,                        -- 화면에 보일 이름(예: 카페, 치이카와)
  keyword      varchar(200) not null,                        -- 실제로 검색한 식(예: 광주 && 카페)
  total_cnt    integer      not null,                        -- 기간 안에 조건에 맞는 게시물 수 전체
  pool_cnt     integer      not null,                        -- 그중 살펴본 게시물 수
  collected_at timestamp    not null default (now() at time zone 'utc'),
  primary key (period_end, source, topic_type, topic_key)
);

create table if not exists public.sns_trend_posts (
  period_end       varchar(10)  not null,
  source           varchar(12)  not null,
  topic_type       varchar(10)  not null,
  topic_key        varchar(60)  not null,
  rank             integer      not null,                    -- 반응(좋아요+댓글) 많은 순 1부터
  published_at     timestamp,
  title            varchar(300),                             -- 블로그 제목(인스타그램은 없음)
  content          varchar(500),                             -- 본문 앞 500자
  tags             varchar(500),                             -- 태그·해시태그를 쉼표로 이은 것
  url              varchar(500) not null,
  likes            integer,
  comments         integer,
  engagement       integer      not null default 0,
  account_size     integer,                                  -- 블로그는 누적 방문자, 인스타그램은 팔로워
  account_category varchar(60),
  is_video         boolean,                                  -- 영상 게시물 여부(인스타그램만)
  collected_at     timestamp    not null default (now() at time zone 'utc'),
  primary key (period_end, source, topic_type, topic_key, rank)
);
create index if not exists ix_sns_trend_posts_topic on public.sns_trend_posts (topic_type, topic_key, period_end);

create table if not exists public.content_references (
  period_end    varchar(10)  not null,
  period_days   integer      not null,
  topic_type    varchar(10)  not null,
  topic_key     varchar(60)  not null,
  topic_label   varchar(60)  not null,
  hashtags      varchar(500),                                -- 자주 나온 해시태그(게시물에서 센 값, LLM이 아님), 쉼표로 이음
  blog_cnt      integer,                                     -- 기간 안 블로그 게시물 수
  insta_cnt     integer,                                     -- 기간 안 인스타그램 게시물 수
  reference_md  text,                                        -- 게시글 참고 자료(LLM). 못 만들었으면 비움
  llm_model     varchar(40),
  generated_at  timestamp    not null default (now() at time zone 'utc'),
  primary key (period_end, topic_type, topic_key)
);

create table if not exists public.video_trend_reports (
  period_end    varchar(10)  not null,
  platform      varchar(12)  not null,                       -- 'youtube' 또는 'instagram'
  kind          varchar(10)  not null,                       -- 'shorts' 또는 'reel'
  n_videos      integer      not null,                       -- 분석한 영상 수
  summary_md    text,                                        -- 트렌드 분석(LLM). 못 만들었으면 비움
  llm_model     varchar(40),
  generated_at  timestamp    not null default (now() at time zone 'utc'),
  primary key (period_end, platform, kind)
);

alter table public.trend_videos
  add column if not exists view_count     bigint,            -- 조회수(유튜브)
  add column if not exists like_count     bigint,            -- 좋아요
  add column if not exists comment_count  bigint,            -- 댓글
  add column if not exists duration_sec   integer,           -- 길이(초, 유튜브)
  add column if not exists published_at   timestamp,        -- 올린 일시
  add column if not exists search_keyword varchar(60),       -- 어떤 말로 찾았는지(업종 이름 또는 트렌드 말)
  add column if not exists period_end     varchar(10);       -- 마지막으로 수집한 기간의 끝 날짜

alter table public.analysis_reports    enable row level security;
alter table public.sns_keyword_stats   enable row level security;
alter table public.sns_trend_posts     enable row level security;
alter table public.content_references  enable row level security;
alter table public.video_trend_reports enable row level security;

commit;

-- ─────────────────────────────────────────────
-- 되돌리기(필요할 때만, 데이터가 있으면 함께 사라진다):
--   drop table if exists public.analysis_reports, public.sns_keyword_stats, public.sns_trend_posts,
--     public.content_references, public.video_trend_reports;
--   alter table public.trend_videos drop column view_count, drop column like_count, drop column comment_count,
--     drop column duration_sec, drop column published_at, drop column search_keyword, drop column period_end;
-- ─────────────────────────────────────────────
