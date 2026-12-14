-- [1/2] 웹사이트와 DB를 하나로 합치기 위해, 웹사이트와 겹치거나 쓰이지 않는 옛 테이블 8개를 정리한다.
-- 근거: docs/DB통합계획.md (웹사이트 models.py를 기준으로 Supabase 한 곳으로 합침)
-- 실행 순서: 이 파일(a)을 먼저, 그 다음 20261203_b_create_web_app_tables.sql(b).
-- 안전장치: 지울 테이블에 행이 1개라도 있으면 아무것도 지우지 않고 멈춘다(예외 발생).
--           그래서 비어 있는 지금(2026-12-02 기준 9개 테이블 모두 행 0개)에만 통과한다.
-- 지우는 테이블 (모두 비어 있고 웹사이트가 쓰지 않음):
--   members, stores            : 이름이 웹사이트 테이블과 같지만 구조·뜻이 달라 새로 만들어야 함
--   trend_formats              : 웹사이트의 trend_videos가 같은 역할
--   inquiries                  : 웹사이트의 leads가 같은 역할
--   reel_projects/reel_cuts/reel_versions : 웹사이트의 content_requests·campaigns가 대신함
--   trend_analysis             : 네이버 키워드 수집을 접었고 웹사이트가 쓰지 않음
-- 남기는 테이블: shortform_videos (숏폼 원자료. 웹사이트에 없는 역할)
-- 되돌리기: 옛 구조가 필요하면 20261125_*.sql 두 파일을 다시 실행하면 된다(데이터는 없었음).

begin;

do $$
declare
  t text;
  n bigint;
  tables text[] := array['reel_cuts','reel_versions','reel_projects','trend_formats',
                         'stores','inquiries','trend_analysis','members'];
begin
  -- 1) 행이 있는지 먼저 전부 확인한다. 하나라도 있으면 여기서 멈춘다.
  foreach t in array tables loop
    if to_regclass('public.' || t) is not null then
      execute format('select count(*) from public.%I', t) into n;
      if n > 0 then
        raise exception '테이블 % 에 행이 % 개 있어 지우지 않습니다. 이 파일을 중단하고 먼저 확인하세요.', t, n;
      end if;
    end if;
  end loop;

  -- 2) 모두 비어 있으면 참조하는 쪽부터 지운다.
  foreach t in array tables loop
    execute format('drop table if exists public.%I cascade', t);
  end loop;
end
$$;

commit;
