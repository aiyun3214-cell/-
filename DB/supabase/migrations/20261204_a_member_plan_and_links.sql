-- [1/2] 회원 요금제·내 가게 칸 추가, 신청·결제를 회원과 잇는 칸 추가 — Supabase(PostgreSQL)
-- 근거: 랜딩 시안(report.html)의 무료/유료 구분과 내 가게 정보, 그리고 회원의 신청·결제 내역 조회.
--   (1) members: 요금제(plan)와 만료일, 내 가게(가게이름·구·동·업종)
--   (2) leads / content_requests / content_payments: member_id 추가(로그인한 회원의 신청·결제를 이어 주는 칸)
-- 적용: Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전하다(add column if not exists).
-- 선행 조건: 20261203_b_create_web_app_tables.sql 까지 적용되어 있어야 한다.
-- 웹사이트 호환: 새 칸은 모두 비어 있어도 되거나 기본값이 있어서, 지금의 웹사이트 코드(models.py)를 고치지 않아도 그대로 돈다.
--   새 칸을 쓰려면 웹개발 담당이 models.py에 같은 칸을 더해야 한다.
-- 바꾸지 않는 것: members.password_hash(NOT NULL). Supabase Auth 회원은 빈 문자열을 넣는 구조라 그대로 맞는다.
-- 외래키(FK)는 만들지 않는다: 웹사이트가 코드로 무결성을 지키는 지금 구조와 같다. 필요하면 팀 결정 뒤에 따로 만든다.

begin;

-- 안전 확인: 대상 표가 있는지
do $$
declare t text;
begin
  foreach t in array array['members', 'leads', 'content_requests', 'content_payments'] loop
    if to_regclass('public.' || t) is null then
      raise exception '% 표가 없습니다. 20261203_b_create_web_app_tables.sql 을 먼저 실행하세요.', t;
    end if;
  end loop;
end
$$;

-- 회원: 요금제와 내 가게
alter table public.members
  add column if not exists plan            varchar(10) not null default 'free' check (plan in ('free', 'paid')),  -- free / paid
  add column if not exists plan_expires_at timestamp,                  -- 유료 요금제 만료 시각(UTC). 비어 있으면 만료 없음 또는 무료
  add column if not exists store_name      varchar(100),               -- 내 가게 이름
  add column if not exists sigungu_code    varchar(5),                 -- 내 가게의 구
  add column if not exists adong_code      varchar(10),                -- 내 가게의 동
  add column if not exists adong_name      varchar(30),
  add column if not exists industry_code   varchar(8),                 -- 내 가게의 업종
  add column if not exists industry_name   varchar(60);

-- 신청·결제를 회원과 잇기(로그인하지 않은 신청자는 비어 있다)
alter table public.leads            add column if not exists member_id integer;
alter table public.content_requests add column if not exists member_id integer;
alter table public.content_payments add column if not exists member_id integer;

create index if not exists ix_leads_member_id            on public.leads (member_id);
create index if not exists ix_content_requests_member_id on public.content_requests (member_id);
create index if not exists ix_content_payments_member_id on public.content_payments (member_id);

commit;

-- ─────────────────────────────────────────────
-- 확인(읽기 전용): 새 칸이 모두 생겼는지. 결과 11행이 나와야 한다.
--   select table_name, column_name, data_type, column_default
--   from information_schema.columns
--   where table_schema = 'public'
--     and ((table_name = 'members' and column_name in ('plan','plan_expires_at','store_name','sigungu_code','adong_code','adong_name','industry_code','industry_name'))
--       or (table_name in ('leads','content_requests','content_payments') and column_name = 'member_id'))
--   order by table_name, column_name;
--
-- 되돌리기(필요할 때만, 새 칸의 데이터가 함께 사라진다):
--   alter table public.members drop column plan, drop column plan_expires_at, drop column store_name, drop column sigungu_code,
--     drop column adong_code, drop column adong_name, drop column industry_code, drop column industry_name;
--   alter table public.leads drop column member_id;
--   alter table public.content_requests drop column member_id;
--   alter table public.content_payments drop column member_id;
-- ─────────────────────────────────────────────
