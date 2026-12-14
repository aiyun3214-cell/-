-- 랜딩 v2가 n8n 자동화 결과를 브라우저에서 읽도록 하는 읽기 전용 함수 2개.
--   landing_dong_reports(구 코드, 업종 코드) : '상권분석보고서 자동 생성' 워크플로가 채운 analysis_reports 중
--                                             그 구·업종의 가장 최근 기준월 보고서(동마다 1개) → report.html
--   landing_video_trends()                   : '쇼츠·릴스 트렌드 수집' 워크플로가 채운 video_trend_reports(최근 분석)와
--                                             trend_videos(그 주 영상 상위 12개) → reels.html
-- 방식은 20261214_a_landing_report_rpc.sql 과 같다. 표에는 공개 정책을 만들지 않고, 정해진 열만 돌려주는 함수에 anon 실행 권한만 준다.
--   - analysis_reports 는 동·업종 단위 통계라 점포 1곳 단위 정보(상호·좌표)가 없다.
--   - trend_videos 는 공개 영상의 제목·주소·썸네일 주소·조회수만 돌려준다(작성자 정보는 표에도 없다).
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다(create or replace). 데이터는 바꾸지 않는다.
-- 되돌리기: drop function if exists public.landing_dong_reports(text, text); drop function if exists public.landing_video_trends();

create or replace function public.landing_dong_reports(p_gu text default '12210', p_sub text default 'I21201')
returns jsonb
language sql
stable
security definer
set search_path = public, pg_temp
as $$
with latest as (
  select max(base_month) m from analysis_reports where sigungu_code = p_gu and sub_code = p_sub
)
select jsonb_build_object(
  'gu_code', p_gu,
  'sub_code', p_sub,
  'base_month', (select m from latest),
  'reports', coalesce((
    select jsonb_agg(jsonb_build_object(
             'adong_code', r.adong_code, 'adong_name', r.adong_name, 'sub_name', r.sub_name,
             'n_stores', r.n_stores, 'grade', r.grade, 'percentile', r.percentile,
             'summary', r.summary, 'report_md', r.report_md,
             'ai_commentary', r.ai_commentary, 'llm_model', r.llm_model,
             'generated_at', r.generated_at
           ) order by r.n_stores desc, r.adong_name)
    from analysis_reports r, latest
    where r.sigungu_code = p_gu and r.sub_code = p_sub and r.base_month = latest.m
  ), '[]'::jsonb)
);
$$;

comment on function public.landing_dong_reports(text, text) is
  '랜딩 v2 상권 보고서용: n8n이 만든 동별 상권분석보고서(구·업종, 최근 기준월). anon 실행 가능.';

create or replace function public.landing_video_trends()
returns jsonb
language sql
stable
security definer
set search_path = public, pg_temp
as $$
with latest as (select max(period_end) p from video_trend_reports)
select jsonb_build_object(
  'period_end', (select p from latest),
  'reports', coalesce((
    select jsonb_agg(jsonb_build_object(
             'platform', v.platform, 'kind', v.kind, 'n_videos', v.n_videos,
             'summary_md', v.summary_md, 'llm_model', v.llm_model, 'generated_at', v.generated_at
           ) order by v.platform)
    from video_trend_reports v, latest where v.period_end = latest.p
  ), '[]'::jsonb),
  'videos', coalesce((
    select jsonb_agg(t) from (
      select platform, kind, title, url, thumbnail_url, view_count, like_count, duration_sec, search_keyword, published_at
      from trend_videos
      where period_end = (select max(period_end) from trend_videos)
      order by coalesce(view_count, 0) desc, coalesce(like_count, 0) desc
      limit 12
    ) t
  ), '[]'::jsonb)
);
$$;

comment on function public.landing_video_trends() is
  '랜딩 v2 릴스 제작기용: n8n이 만든 최근 쇼츠·릴스 트렌드 분석과 영상 상위 12개. anon 실행 가능.';

revoke all on function public.landing_dong_reports(text, text) from public;
revoke all on function public.landing_video_trends() from public;
grant execute on function public.landing_dong_reports(text, text) to anon, authenticated;
grant execute on function public.landing_video_trends() to anon, authenticated;
