-- 랜딩 v2 상권 보고서(HTML/랜딩_v2/report.html)가 브라우저에서 Supabase를 직접 읽도록 하는 읽기 전용 함수 1개.
-- 근거: 웹사이트_DB연결_가이드.md 4절 "브라우저에서 Supabase로 직접 읽게 만들 때만 정책이 필요합니다".
--
-- 방식: 표(stores, metric_* 등)에는 공개 정책을 만들지 않는다. 대신 집계값만 돌려주는 함수 public.landing_report(구 코드)를
--       만들고, 공개 키(anon)에는 이 함수 실행 권한만 준다.
--   - 점포 1곳 단위 정보(상호·지점명·정확한 좌표)는 돌려주지 않는다. 구·동·250m 격자·업종 단위 숫자만 돌려준다.
--   - 표를 anon에 열면 76,445행과 상호를 누구나 내려받을 수 있게 되므로 그렇게 하지 않는다.
--   - 함수는 security definer(만든 사람 권한)로 돌아 RLS를 지나가지만, 안에서 정한 집계 쿼리만 실행한다.
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다(create or replace).
-- 데이터는 바꾸지 않는다(읽기만).
-- 되돌리기: drop function if exists public.landing_report(text);

create or replace function public.landing_report(p_gu text default '12210')
returns jsonb
language sql
stable
security definer
set search_path = public, pg_temp
as $$
with
gu as (select * from stores where sigungu_code = p_gu),
-- 경쟁 강도·입지 계수 대상 소분류 14종(웹사이트/app/config.py COMP_SUB_CODES와 같다)
subs(sub_code, ord) as (
  select * from unnest(array['I21201','I20101','I20107','I21006','I21007','I21001','I21104',
                             'S20701','S20702','S20703','G20405','P10603','R10307','P10501']) with ordinality
),
sub_names as (
  select distinct on (s.sub_code) s.sub_code, s.sub_name
  from stores s join subs using (sub_code)
  order by s.sub_code
),
dong_cnt as (
  select adong_code, adong_name, count(*) n,
         count(*) filter (where large_code = 'I2') food,
         count(*) filter (where sub_code = 'I21201') cafe
  from gu group by 1, 2
),
grid_cnt as (
  select sg.grid_id, count(*) n, count(*) filter (where s.large_code = 'I2') food
  from gu s join metric_store_grid sg using (store_id)
  group by 1
),
top_grids as (
  (select grid_id, 'all' kind from grid_cnt order by n desc limit 4)
  union all
  (select grid_id, 'food' kind from grid_cnt order by food desc limit 1)
)
select jsonb_build_object(
  'gu_code', p_gu,
  'gu_name', (select sigungu_name from gu limit 1),
  'base_month', (select value from data_meta where key = 'base_month'),
  'city_total', (select count(*) from stores),
  'gus', (select jsonb_agg(jsonb_build_object('code', sigungu_code, 'name', sigungu_name, 'n', n) order by sigungu_code)
          from (select sigungu_code, sigungu_name, count(*) n from stores group by 1, 2) t),
  'total', (select count(*) from gu),
  'n_dong', (select count(*) from dong_cnt),
  'large', (select jsonb_agg(jsonb_build_object('code', large_code, 'name', large_name, 'n', n) order by n desc)
            from (select large_code, large_name, count(*) n from gu group by 1, 2) t),
  'food_mid', (select jsonb_agg(jsonb_build_object('code', mid_code, 'name', mid_name, 'n', n) order by n desc)
               from (select mid_code, mid_name, count(*) n from gu where large_code = 'I2' group by 1, 2) t),
  -- 소분류별: 광주 전체와 5개 구의 반경 300m 같은 업종 점포 수(중앙값·상위 10%), 이 구의 입지 계수
  'comp', (select jsonb_agg(jsonb_build_object(
              'code', su.sub_code,
              'name', sn.sub_name,
              'city', (select jsonb_build_object('n_stores', c.n_stores, 'median', c.median, 'p90', c.p90)
                       from metric_comp_summary c where c.scope_type = 'city' and c.sub_code = su.sub_code),
              'gus', (select jsonb_object_agg(c.scope_code, c.median)
                      from metric_comp_summary c where c.scope_type = 'gu' and c.sub_code = su.sub_code),
              'lq', (select l.lq from metric_lq l where l.sigungu_code = p_gu and l.sub_code = su.sub_code)
            ) order by su.ord)
           from subs su left join sub_names sn using (sub_code)),
  -- 점포가 가장 많은 동
  'top_dong', (select jsonb_build_object('code', d.adong_code, 'name', d.adong_name, 'n', d.n,
                                         'food', d.food, 'cafe', d.cafe, 'entropy', md.entropy)
               from dong_cnt d left join metric_diversity md using (adong_code)
               order by d.n desc limit 1),
  -- 250m 격자: 점포가 많은 4곳(kind=all) + 음식점이 가장 많은 1곳(kind=food), 격자별 많은 소분류 3개
  'hotspots', (select jsonb_agg(jsonb_build_object(
                  'kind', tg.kind, 'lat', g.center_lat, 'lon', g.center_lon,
                  'n', gc.n, 'food', gc.food,
                  'dong', (select s.adong_name from gu s join metric_store_grid sg using (store_id)
                           where sg.grid_id = tg.grid_id group by 1 order by count(*) desc limit 1),
                  'top_subs', (select jsonb_agg(jsonb_build_object('name', t.sub_name, 'n', t.n))
                               from (select s.sub_name, count(*) n
                                     from gu s join metric_store_grid sg using (store_id)
                                     where sg.grid_id = tg.grid_id
                                     group by 1 order by n desc limit 3) t)
                ) order by tg.kind, gc.n desc)
               from top_grids tg join metric_grid g using (grid_id) join grid_cnt gc using (grid_id))
);
$$;

comment on function public.landing_report(text) is
  '랜딩 v2 상권 보고서용 집계(구 단위). 점포 1곳 단위 정보는 돌려주지 않는다. anon 실행 가능.';

-- 실행 권한: 기본(public)에서 빼고 공개 키(anon)·로그인 회원(authenticated)에만 준다.
revoke all on function public.landing_report(text) from public;
grant execute on function public.landing_report(text) to anon, authenticated;
