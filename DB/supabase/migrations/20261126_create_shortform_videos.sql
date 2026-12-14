-- 숏폼 영상 원자료 테이블 1개 — Supabase(PostgreSQL)
--   shortform_videos(숏폼 영상 원자료): 유튜브 쇼츠·인스타 릴스·틱톡 영상 1건 = 1행
-- 근거: data/숏폼_최근2주_원자료.xlsx (3개 시트: 유튜브쇼츠 476, 인스타릴스 27, 틱톡 38행).
--       왜 trend_formats(랭킹)와 나누는지는 docs/적재_분리_이유.md, 컬럼 설명은 docs/DB설계서.md 3.10절.
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다.
-- 선행 조건: 20261125_create_members_and_trend_analysis.sql 이 먼저 적용되어 있어야 한다
--            (set_updated_at() 함수를 쓴다).
-- 이 파일은 테이블과 컬럼만 만든다. 데이터는 넣지 않는다(적재 스크립트는 따로, 아직 없음).
-- 보안: RLS를 켜고 공개 정책을 만들지 않는다. 서버(service_role 키)만 접근 가능.
--       작성자 이름 등이 있고 이용 조건을 아직 확인하지 못했으므로 사용자에게 직접 보여 주지 않는다.
-- 저작권·개인정보: 영상 파일은 저장하지 않는다(링크·썸네일 주소·통계만).
--       유튜브 설명(description)은 이메일이 섞여 있어 저장하지 않는다.

begin;

create table if not exists public.shortform_videos (
  id               bigint generated always as identity primary key,

  -- 어떤 영상인가
  platform         text not null
                   check (platform in ('youtube_shorts','instagram_reels','tiktok')),
  external_id      text not null,                          -- 유튜브 video_id / 인스타 code / 틱톡 video_id (글자로 저장: 틱톡 번호는 19자리)
  url              text not null check (url ~* '^https?://'),
  thumbnail_url    text check (thumbnail_url is null or thumbnail_url ~* '^https?://'),  -- 유튜브만 있음

  -- 누가 올렸나 (공개 계정 이름. 사용자 화면에 보여 줄 때는 출처 표기용으로만 쓴다)
  author_id        text,                                   -- 유튜브 channel_id (다른 플랫폼은 없음)
  author_name      text not null,                          -- 채널명 / 인스타 계정 / 틱톡 작성자
  follower_count   bigint check (follower_count >= 0),     -- 유튜브 구독자 / 틱톡 팔로워 (인스타는 파일에 없음)

  -- 영상 내용
  posted_at        timestamptz not null,                   -- 게시 시각 (파일은 한국 시간이라 +09:00을 붙여 저장)
  duration_sec     integer check (duration_sec > 0),       -- 인스타는 파일에 없음
  title            text,                                   -- 유튜브 제목
  caption          text,                                   -- 인스타·틱톡 캡션
  hashtags         text[] not null default '{}',           -- 유튜브 tags / 틱톡 hashtags (인스타는 캡션에서 뽑아야 함)
  language         text,                                   -- 유튜브 audio_language / 틱톡 text_language
  music_title      text,                                   -- 인스타·틱톡
  music_artist     text,                                   -- 인스타 music_artist / 틱톡 music_author

  -- 반응 수 (수집 시점의 값). 플랫폼이 주지 않는 값은 비워 둔다
  view_count       bigint check (view_count >= 0),         -- 인스타는 파일에 없음
  like_count       bigint check (like_count >= 0),         -- 유튜브는 숨긴 영상이 있어 빈 값 가능
  comment_count    bigint check (comment_count >= 0),
  share_count      bigint check (share_count >= 0),        -- 인스타·틱톡
  save_count       bigint check (save_count >= 0),         -- 틱톡

  -- 플랫폼마다 다른 나머지 칸
  --   youtube_shorts : category_id, subs_hidden, 제목 특징(has_question 등은 저장하지 않고 필요할 때 계산)
  --   instagram_reels: verified, reposts, likes_hidden, original_audio
  --   tiktok         : music_original, location_created
  extra            jsonb not null default '{}'::jsonb,

  -- 수집 기록
  week_start       date not null,                          -- 수집한 주의 월요일. 같은 영상도 주마다 한 행씩 쌓인다
  collected_at     timestamptz not null default now(),     -- 실제 수집(적재) 시각
  collect_route    text,                                   -- 모은 경로. 파일의 검색입구/entrance 값 (예: 11-25-최신순, 한국 해시태그 추첨 #수능)

  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),

  constraint shortform_videos_extra_is_object check (jsonb_typeof(extra) = 'object'),
  constraint shortform_videos_week_is_monday  check (extract(isodow from week_start) = 1),
  constraint shortform_videos_unique unique (platform, external_id, week_start)
);

create index if not exists idx_shortform_videos_week_platform on public.shortform_videos(week_start, platform);
create index if not exists idx_shortform_videos_posted        on public.shortform_videos(posted_at desc);

drop trigger if exists trg_shortform_videos_updated_at on public.shortform_videos;
create trigger trg_shortform_videos_updated_at
  before update on public.shortform_videos
  for each row execute function public.set_updated_at();

alter table public.shortform_videos enable row level security;

commit;

-- ─────────────────────────────────────────────
-- 되돌리기(필요할 때만, 데이터가 있으면 함께 사라진다):
--   drop table if exists public.shortform_videos;
-- ─────────────────────────────────────────────
