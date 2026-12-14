-- 비어 있는 표 6개를 지운다 — Supabase(PostgreSQL)
-- 사용자 결정(2026-12-02): "비어 있는 표는 빼 두고, 나중에 데이터를 넣을 수 있을 때 다시 추가한다. 회원 표는 남긴다."
--   지우는 표: shortform_videos, leads, content_requests, content_payments, campaigns, campaign_files   (6개, 모두 0행)
--   남기는 표: members(비어 있지만 사용자 요청으로 유지), member_sessions(로그인 상태. members와 한 몸이라 같이 유지)
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다(없는 표는 건너뜀).
-- 안전장치: 아래 표 중 하나라도 데이터가 1행 이상 있으면 아무것도 지우지 않고 멈춘다.
-- 다시 만들려면(구조만 복구됨, 데이터는 없다):
--   leads·content_requests·content_payments·campaigns·campaign_files → 20261203_b_create_web_app_tables.sql 을 다시 실행
--     (이미 있는 표는 건너뛰므로 안전. 회원 연결 칸 member_id는 20261204_a_member_plan_and_links.sql 을 이어서 실행)
--   shortform_videos → 20261126_create_shortform_videos.sql 을 다시 실행
-- 웹사이트(FastAPI)가 이 DB에 연결되면 위 표들이 필요하므로, 연결 전에 위 파일로 다시 만들어야 한다.

begin;

do $$
declare
  t text;
  n bigint;
begin
  foreach t in array array['shortform_videos', 'leads', 'content_requests', 'content_payments', 'campaigns', 'campaign_files'] loop
    if to_regclass('public.' || t) is not null then
      execute format('select count(*) from public.%I', t) into n;
      if n > 0 then
        raise exception '% 표에 데이터가 % 행 있어 지우지 않습니다. 아무것도 지워지지 않았습니다.', t, n;
      end if;
    end if;
  end loop;
end
$$;

drop table if exists public.shortform_videos, public.leads, public.content_requests,
                     public.content_payments, public.campaigns, public.campaign_files;

commit;
