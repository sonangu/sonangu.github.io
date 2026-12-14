-- =============================================================================
-- 팀플 브리지 (Teamplay Bridge) — Supabase 스키마 v2
--   파일: sites/leeyongseung/apps/teamplay-bridge-supabase.sql
--   실행: Supabase Dashboard → SQL Editor → 이 파일 전체를 붙여넣고 Run (한 번만)
--         (다시 실행해도 안전하도록 작성했습니다. 기존 데이터는 지우지 않습니다.)
--
--   테이블
--     Classes      → public.tp_classes        수업(코드·학기·주차·교수 PIN 해시·평가항목 정의)
--     Teams        → public.tp_teams          조
--     Members      → public.tp_members        조원(학번·이름·개인 PIN 해시)
--     Logs         → public.tp_logs           주차별 진행·기여 기록
--     Evaluations  → public.tp_evaluations    조원평가 점수(scores jsonb — 항목별 점수)
--     EvalFiles    → public.tp_eval_attachments  제출된 평가서 파일/링크
--     Templates    → public.tp_templates      수업별 평가 양식(파일/링크/텍스트)
--     Reports      → public.tp_reports        중간평가 보고서 제출물
--
--   설계 요점
--     · 평가항목은 수업마다 다를 수 있으므로 tp_classes.eval_criteria(jsonb)에
--       [{key, names:{ko,zh,vi}}...] 로 저장하고, 응답은 tp_evaluations.scores(jsonb)에
--       {"creativity":5,"contribution":4,...} 로 저장한다. 집계는 항목 수에 관계없이
--       tp_eval_summary 가 동적으로 계산한다.
--     · 모든 읽기/쓰기는 아래 RPC(tp_*)로만. 테이블은 RLS를 켜고 공개 정책을 두지 않으며
--       anon/authenticated 의 테이블 권한도 회수했다. anon key가 공개되어도 PIN 검증을
--       거치는 함수만 실행된다(security definer).
--     · PIN은 SHA-256 해시로만 저장한다(교실용 출입 열쇠).
--     · 파일은 2MB 이하까지 data URL로 DB에 저장한다. 더 큰 파일은 Supabase Storage나
--       외부 링크를 쓰고 링크만 저장하는 것을 권장한다.
--     · 클라이언트 호출: ${SUPABASE_URL}/rest/v1/rpc/<함수명> (pure fetch)
-- =============================================================================

create extension if not exists pgcrypto;

-- -----------------------------------------------------------------------------
-- 1. 테이블
-- -----------------------------------------------------------------------------
create table if not exists public.tp_classes (
  code          text primary key,
  name          text not null,
  semester      text default '',
  weeks         int  not null default 15 check (weeks between 1 and 30),
  current_week  int  not null default 1 check (current_week between 1 and 30),
  pin_hash      text not null,
  eval_criteria jsonb not null default '[
    {"key":"creativity","names":{"ko":"창의성","zh":"创造力","vi":"Sáng tạo"}},
    {"key":"contribution","names":{"ko":"기여도","zh":"贡献度","vi":"Đóng góp"}},
    {"key":"diligence","names":{"ko":"성실도","zh":"诚实度(责任心)","vi":"Chuyên cần"}},
    {"key":"participation","names":{"ko":"참여도","zh":"参与度","vi":"Tham gia"}},
    {"key":"cooperation","names":{"ko":"협동성","zh":"合作性","vi":"Hợp tác"}}
  ]'::jsonb,
  created_at    timestamptz not null default now()
);

-- 이전 버전(참여도·책임감·소통 고정 컬럼)에서 올라오는 경우를 위한 보정
alter table public.tp_classes add column if not exists eval_criteria jsonb not null default '[]'::jsonb;

create table if not exists public.tp_teams (
  id         uuid primary key default gen_random_uuid(),
  class_code text not null references public.tp_classes(code) on delete cascade,
  name       text not null,
  created_at timestamptz not null default now()
);
create index if not exists tp_teams_class_idx on public.tp_teams(class_code, created_at);

create table if not exists public.tp_members (
  id         uuid primary key default gen_random_uuid(),
  class_code text not null references public.tp_classes(code) on delete cascade,
  team_id    uuid not null references public.tp_teams(id) on delete cascade,
  sid        text not null,
  name       text not null,
  pin_hash   text not null,
  joined_at  timestamptz not null default now(),
  unique (team_id, sid)
);
create index if not exists tp_members_team_idx on public.tp_members(team_id);
-- 학번은 대소문자·앞뒤 공백을 무시하고 한 사람으로 본다(같은 조에 중복 등록 방지)
create unique index if not exists tp_members_team_sid_norm_idx on public.tp_members (team_id, upper(btrim(sid)));

create table if not exists public.tp_logs (
  id         uuid primary key default gen_random_uuid(),
  class_code text not null references public.tp_classes(code) on delete cascade,
  team_id    uuid not null references public.tp_teams(id) on delete cascade,
  sid        text not null,
  week       int  not null check (week between 1 and 30),
  role       text default '',
  content    text default '',
  link       text default '',
  status     text not null default 'doing' check (status in ('done','doing','todo')),
  file_name  text default '',
  mime       text default '',
  size_bytes int  default 0,
  data_url   text default '',
  updated_at timestamptz not null default now(),
  unique (team_id, sid, week)
);
create index if not exists tp_logs_class_week_idx on public.tp_logs(class_code, week);
-- 주간 활동 기록에 붙인 사진·문서(2026-12-14 추가)
alter table public.tp_logs add column if not exists file_name  text default '';
alter table public.tp_logs add column if not exists mime       text default '';
alter table public.tp_logs add column if not exists size_bytes int  default 0;
alter table public.tp_logs add column if not exists data_url   text default '';

create table if not exists public.tp_evaluations (
  id         uuid primary key default gen_random_uuid(),
  class_code text not null references public.tp_classes(code) on delete cascade,
  team_id    uuid not null references public.tp_teams(id) on delete cascade,
  week       int  not null check (week between 1 and 30),
  from_sid   text not null,
  to_sid     text not null,
  scores     jsonb not null default '{}'::jsonb,
  comment    text default '',
  created_at timestamptz not null default now(),
  unique (team_id, week, from_sid, to_sid)
);
create index if not exists tp_evaluations_class_idx on public.tp_evaluations(class_code, week);
alter table public.tp_evaluations add column if not exists scores jsonb not null default '{}'::jsonb;
alter table public.tp_evaluations add column if not exists comment text default '';

-- 예전 3개 고정 컬럼이 남아 있는 경우 scores 로 옮긴 뒤 컬럼을 정리한다.
do $$
begin
  if exists (select 1 from information_schema.columns
              where table_schema='public' and table_name='tp_evaluations' and column_name='participation') then
    update public.tp_evaluations
       set scores = jsonb_strip_nulls(jsonb_build_object(
             'creativity', participation,
             'contribution', responsibility,
             'diligence', communication))
     where scores = '{}'::jsonb;
    alter table public.tp_evaluations drop column if exists participation;
    alter table public.tp_evaluations drop column if exists responsibility;
    alter table public.tp_evaluations drop column if exists communication;
  end if;
end $$;

create table if not exists public.tp_eval_attachments (
  id         uuid primary key default gen_random_uuid(),
  class_code text not null references public.tp_classes(code) on delete cascade,
  team_id    uuid not null references public.tp_teams(id) on delete cascade,
  week       int  not null check (week between 1 and 30),
  from_sid   text not null,
  link       text default '',
  file_name  text default '',
  mime       text default '',
  data_url   text default '',
  created_at timestamptz not null default now(),
  unique (team_id, week, from_sid)
);

create table if not exists public.tp_templates (
  id         uuid primary key default gen_random_uuid(),
  class_code text not null references public.tp_classes(code) on delete cascade,
  kind       text not null default 'mid' check (kind in ('mid','peer')),
  title      text not null,
  mode       text not null default 'text' check (mode in ('file','link','text')),
  content    text default '',
  link       text default '',
  file_name  text default '',
  mime       text default '',
  size_bytes int  default 0,
  data_url   text default '',
  created_at timestamptz not null default now()
);
create index if not exists tp_templates_class_idx on public.tp_templates(class_code, kind);

create table if not exists public.tp_reports (
  id         uuid primary key default gen_random_uuid(),
  class_code text not null references public.tp_classes(code) on delete cascade,
  team_id    uuid not null references public.tp_teams(id) on delete cascade,
  sid        text not null,
  week       int  not null check (week between 1 and 30),
  title      text default '',
  content    text default '',
  link       text default '',
  file_name  text default '',
  mime       text default '',
  size_bytes int  default 0,
  data_url   text default '',
  updated_at timestamptz not null default now(),
  unique (team_id, sid, week)
);
create index if not exists tp_reports_class_idx on public.tp_reports(class_code);

-- 토론 기록(회의록) — 하루에 여러 건 누적 가능
create table if not exists public.tp_discussions (
  id              uuid primary key default gen_random_uuid(),
  class_code      text not null references public.tp_classes(code) on delete cascade,
  team_id         uuid not null references public.tp_teams(id) on delete cascade,
  disc_date       date not null default current_date,
  topic           text not null,
  content         text not null,
  created_by_sid  text not null,
  created_by_name text default '',
  file_name       text default '',
  mime            text default '',
  size_bytes      int  default 0,
  data_url        text default '',
  created_at      timestamptz not null default now()
);
create index if not exists tp_discussions_team_idx on public.tp_discussions(team_id, disc_date desc);
-- 토론 기록에 붙인 사진·문서(2026-12-14 추가)
alter table public.tp_discussions add column if not exists file_name  text default '';
alter table public.tp_discussions add column if not exists mime       text default '';
alter table public.tp_discussions add column if not exists size_bytes int  default 0;
alter table public.tp_discussions add column if not exists data_url   text default '';

-- 팀 발표 자료 (중간/최종, 파일 또는 외부 링크)
create table if not exists public.tp_decks (
  id               uuid primary key default gen_random_uuid(),
  class_code       text not null references public.tp_classes(code) on delete cascade,
  team_id          uuid not null references public.tp_teams(id) on delete cascade,
  title            text not null,
  kind             text not null default 'mid' check (kind in ('mid','final')),
  link             text default '',
  file_name        text default '',
  mime             text default '',
  size_bytes       int  default 0,
  data_url         text default '',
  uploaded_by_sid  text default '',
  uploaded_by_name text default '',
  created_at       timestamptz not null default now()
);
create index if not exists tp_decks_team_idx on public.tp_decks(team_id, created_at desc);

-- -----------------------------------------------------------------------------
-- 2. RLS — 공개 정책 없음(테이블 직접 접근 차단). 모든 접근은 RPC로만.
-- -----------------------------------------------------------------------------
alter table public.tp_classes          enable row level security;
alter table public.tp_teams            enable row level security;
alter table public.tp_members          enable row level security;
alter table public.tp_logs             enable row level security;
alter table public.tp_evaluations      enable row level security;
alter table public.tp_eval_attachments enable row level security;
alter table public.tp_templates        enable row level security;
alter table public.tp_reports          enable row level security;
alter table public.tp_discussions      enable row level security;
alter table public.tp_decks            enable row level security;

revoke all on public.tp_classes          from anon, authenticated;
revoke all on public.tp_teams            from anon, authenticated;
revoke all on public.tp_members          from anon, authenticated;
revoke all on public.tp_logs             from anon, authenticated;
revoke all on public.tp_evaluations      from anon, authenticated;
revoke all on public.tp_eval_attachments from anon, authenticated;
revoke all on public.tp_templates        from anon, authenticated;
revoke all on public.tp_reports          from anon, authenticated;
revoke all on public.tp_discussions      from anon, authenticated;
revoke all on public.tp_decks            from anon, authenticated;

-- -----------------------------------------------------------------------------
-- 3. 내부 도우미
-- -----------------------------------------------------------------------------
create or replace function public.tp_pin_hash(p_pin text)
returns text language sql immutable as $$
  select encode(extensions.digest(convert_to(coalesce(p_pin, ''), 'UTF8'), 'sha256'), 'hex');
$$;

create or replace function public.tp_default_criteria()
returns jsonb language sql immutable as $$
  select '[
    {"key":"creativity","names":{"ko":"창의성","zh":"创造力","vi":"Sáng tạo"}},
    {"key":"contribution","names":{"ko":"기여도","zh":"贡献度","vi":"Đóng góp"}},
    {"key":"diligence","names":{"ko":"성실도","zh":"诚实度(责任心)","vi":"Chuyên cần"}},
    {"key":"participation","names":{"ko":"참여도","zh":"参与度","vi":"Tham gia"}},
    {"key":"cooperation","names":{"ko":"협동성","zh":"合作性","vi":"Hợp tác"}}
  ]'::jsonb;
$$;

create or replace function public.tp_class_json(c public.tp_classes)
returns jsonb language sql immutable as $$
  select jsonb_build_object(
    'code', c.code, 'name', c.name, 'univ', coalesce(c.univ, ''), 'profName', coalesce(c.prof_name, ''),
    'semester', coalesce(c.semester, ''),
    'weeks', c.weeks, 'currentWeek', c.current_week,
    'criteria', coalesce(nullif(c.eval_criteria, '[]'::jsonb), public.tp_default_criteria())
  );
$$;

-- -----------------------------------------------------------------------------
-- 4. RPC — 수업 / 평가항목
-- -----------------------------------------------------------------------------
drop function if exists public.tp_ping();
drop function if exists public.tp_create_class(text,text,text,int,text);
drop function if exists public.tp_create_class(text,text,text,int,text,jsonb);
drop function if exists public.tp_create_class(text,text,text,int,text,jsonb,text,text);
drop function if exists public.tp_get_class(text);
drop function if exists public.tp_auth_class(text,text);
drop function if exists public.tp_set_week(text,text,int);
drop function if exists public.tp_create_team(text,text,text);
drop function if exists public.tp_delete_team(text,text,text);
drop function if exists public.tp_join(text,text,text,text,text);
drop function if exists public.tp_save_log(text,text,text,text,int,text,text,text,text);
drop function if exists public.tp_class_data(text);
drop function if exists public.tp_save_eval(text,text,text,text,int,jsonb);
drop function if exists public.tp_save_eval(text,text,text,text,int,jsonb,jsonb);
drop function if exists public.tp_eval_status(text,text,text,int);
drop function if exists public.tp_eval_summary(text,text);
drop function if exists public.tp_save_template(text,text,text,text,text,text,text,text,text,int,text);
drop function if exists public.tp_delete_template(text,text,text);
drop function if exists public.tp_save_report(text,text,text,text,int,text,text,text,text,text,int,text);
drop function if exists public.tp_set_criteria(text,text,jsonb);
drop function if exists public.tp_update_class_info(text,text,text,text,int,text,text,text);
drop function if exists public.tp_add_discussion(text,text,text,text,text,text,text);
drop function if exists public.tp_delete_discussion(text,text,text,text,text);
drop function if exists public.tp_save_deck(text,text,text,text,text,text,text,text,text,int,text);
drop function if exists public.tp_delete_deck(text,text,text,text,text);

create or replace function public.tp_ping()
returns jsonb language sql security definer set search_path = public, pg_temp as $$
  select jsonb_build_object('ok', true, 'mode', 'supabase', 'version', 2);
$$;

create or replace function public.tp_create_class(
  p_code text, p_name text, p_semester text default '', p_weeks int default 15,
  p_pin text default '', p_criteria jsonb default null, p_univ text default '', p_prof_name text default ''
)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_name text := trim(coalesce(p_name, ''));
  v_weeks int := greatest(1, least(30, coalesce(p_weeks, 15)));
  v_criteria jsonb := coalesce(nullif(p_criteria, 'null'::jsonb), public.tp_default_criteria());
  r public.tp_classes;
begin
  if v_code = '' or length(v_code) > 24 or v_name = '' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if coalesce(p_pin, '') !~ '^[0-9]{4}$' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if jsonb_typeof(v_criteria) <> 'array' or jsonb_array_length(v_criteria) = 0 then
    v_criteria := public.tp_default_criteria();
  end if;
  if exists (select 1 from public.tp_classes c where c.code = v_code) then
    return jsonb_build_object('ok', false, 'error', 'code_exists');
  end if;

  insert into public.tp_classes (code, name, univ, prof_name, semester, weeks, current_week, pin_hash, eval_criteria)
  values (v_code, v_name, trim(coalesce(p_univ, '')), trim(coalesce(p_prof_name, '')), trim(coalesce(p_semester, '')), v_weeks, 1, public.tp_pin_hash(p_pin), v_criteria)
  returning * into r;

  return jsonb_build_object('ok', true, 'class', public.tp_class_json(r));
end $$;

create or replace function public.tp_get_class(p_code text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  c public.tp_classes;
  v_teams jsonb;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;

  select coalesce(jsonb_agg(jsonb_build_object(
           'id', t.id, 'name', t.name,
           'memberCount', (select count(*) from public.tp_members m where m.team_id = t.id)
         ) order by t.created_at), '[]'::jsonb)
    into v_teams
    from public.tp_teams t where t.class_code = v_code;

  return jsonb_build_object('ok', true, 'class', public.tp_class_json(c), 'teams', v_teams);
end $$;

create or replace function public.tp_auth_class(p_code text, p_pin text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  c public.tp_classes;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'pin_wrong'); end if;
  return jsonb_build_object('ok', true, 'class', public.tp_class_json(c));
end $$;

create or replace function public.tp_set_week(p_code text, p_pin text, p_week int)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  c public.tp_classes;
  v_week int;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'pin_wrong'); end if;
  v_week := greatest(1, least(c.weeks, coalesce(p_week, 1)));
  update public.tp_classes set current_week = v_week where code = v_code;
  return jsonb_build_object('ok', true, 'week', v_week);
end $$;

create or replace function public.tp_update_class_info(
  p_code text,
  p_pin text,
  p_name text,
  p_semester text default '',
  p_weeks int default 15,
  p_univ text default '',
  p_prof_name text default '',
  p_new_pin text default ''
)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_name text := trim(coalesce(p_name, ''));
  v_weeks int := greatest(1, least(30, coalesce(p_weeks, 15)));
  v_new_pin text := trim(coalesce(p_new_pin, ''));
  c public.tp_classes;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then
    return jsonb_build_object('ok', false, 'error', 'class_not_found');
  end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'pin_wrong');
  end if;
  if v_name = '' or length(v_name) > 70 then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if v_new_pin <> '' and v_new_pin !~ '^[0-9]{4}$' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;

  update public.tp_classes set
    name        = v_name,
    semester    = left(trim(coalesce(p_semester, '')), 30),
    weeks       = v_weeks,
    current_week = least(greatest(coalesce(current_week, 1), 1), v_weeks),
    univ        = left(trim(coalesce(p_univ, '')), 30),
    prof_name   = left(trim(coalesce(p_prof_name, '')), 30),
    pin_hash    = case when v_new_pin = '' then pin_hash else public.tp_pin_hash(v_new_pin) end
  where code = v_code
  returning * into c;

  return jsonb_build_object('ok', true, 'class', public.tp_class_json(c), 'changedPin', (v_new_pin <> ''));
end $$;

-- 수업 정보(수업명·학기·주차·대학·교수명) 및 관리 PIN 변경
drop function if exists public.tp_update_class_info(text,text,text,text,int,text,text,text);

-- 평가항목 수정 (항목 추가·삭제·이름 변경)
create or replace function public.tp_set_criteria(p_code text, p_pin text, p_criteria jsonb)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  c public.tp_classes;
  v_clean jsonb;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'pin_wrong'); end if;
  if p_criteria is null or jsonb_typeof(p_criteria) <> 'array'
     or jsonb_array_length(p_criteria) = 0 or jsonb_array_length(p_criteria) > 8 then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;

  select jsonb_agg(jsonb_build_object(
           'key', coalesce(nullif(item->>'key', ''), 'c' || idx),
           'names', jsonb_build_object(
              'ko', coalesce(nullif(item->'names'->>'ko', ''), item->'names'->>'en', ''),
              'zh', coalesce(nullif(item->'names'->>'zh', ''), item->'names'->>'ko', ''),
              'vi', coalesce(nullif(item->'names'->>'vi', ''), item->'names'->>'ko', '')
           )
         ) order by idx)
    into v_clean
    from jsonb_array_elements(p_criteria) with ordinality as x(item, idx);

  if v_clean is null then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;

  update public.tp_classes set eval_criteria = v_clean where code = v_code;
  select * into c from public.tp_classes where code = v_code;
  return jsonb_build_object('ok', true, 'class', public.tp_class_json(c));
end $$;

create or replace function public.tp_teams_json(p_code text)
returns jsonb language sql security definer set search_path = public, pg_temp as $$
  select coalesce(jsonb_agg(jsonb_build_object(
           'id', t.id, 'name', t.name,
           'memberCount', (select count(*) from public.tp_members m where m.team_id = t.id)
         ) order by t.created_at), '[]'::jsonb)
    from public.tp_teams t where t.class_code = p_code;
$$;

create or replace function public.tp_create_team(p_code text, p_pin text, p_name text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_name text := trim(coalesce(p_name, ''));
  c public.tp_classes;
  v_count int;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'pin_wrong'); end if;
  if v_name = '' or length(v_name) > 40 then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  select count(*) into v_count from public.tp_teams t where t.class_code = v_code;
  if v_count >= 40 then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  insert into public.tp_teams (class_code, name) values (v_code, v_name);
  return jsonb_build_object('ok', true, 'teams', public.tp_teams_json(v_code));
end $$;

create or replace function public.tp_delete_team(p_code text, p_pin text, p_team_id text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  c public.tp_classes;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'pin_wrong'); end if;
  delete from public.tp_teams t where t.class_code = v_code and t.id::text = coalesce(p_team_id, '');
  return jsonb_build_object('ok', true);
end $$;

-- -----------------------------------------------------------------------------
-- 5. RPC — 학생 입장 / 기록 / 보고서
-- -----------------------------------------------------------------------------
-- 이전 5인자 버전은 지운다(학번 정규화·중복 방지 이전 함수)
drop function if exists public.tp_join(text, text, text, text, text);

create or replace function public.tp_join(p_code text, p_team_id text, p_sid text, p_name text default '', p_pin text default '', p_force boolean default false)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_sid  text := upper(btrim(coalesce(p_sid, '')));
  v_name text := trim(coalesce(p_name, ''));
  c public.tp_classes;
  t public.tp_teams;
  m public.tp_members;
  dup public.tp_members;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;

  select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
  if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;

  if v_sid = '' or length(v_sid) > 20 then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if coalesce(p_pin, '') !~ '^[0-9]{4}$' then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;

  -- 같은 조에 이미 있는 학번이면(대소문자·공백 무시) 새로 만들지 않고 기존 조원으로 입장
  select * into m from public.tp_members
   where team_id = t.id and upper(btrim(sid)) = v_sid
   order by joined_at limit 1;
  if found then
    if m.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'login_fail'); end if;
    if v_name <> '' and lower(btrim(m.name)) <> lower(v_name) then
      update public.tp_members set name = v_name where id = m.id returning * into m;
    end if;
  else
    if v_name = '' then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
    -- 학번은 다르지만 같은 이름이 이미 있으면 재입장 실수일 수 있으므로 먼저 확인을 구한다
    if not coalesce(p_force, false) then
      select * into dup from public.tp_members
       where team_id = t.id and lower(btrim(name)) = lower(v_name)
       order by joined_at limit 1;
      if found then
        return jsonb_build_object('ok', false, 'error', 'name_exists',
          'existing', jsonb_build_object('sid', dup.sid, 'name', dup.name, 'sidHint', right(dup.sid, 4)));
      end if;
    end if;
    insert into public.tp_members (class_code, team_id, sid, name, pin_hash)
    values (v_code, t.id, v_sid, v_name, public.tp_pin_hash(p_pin))
    returning * into m;
  end if;

  return jsonb_build_object('ok', true,
    'member', jsonb_build_object('sid', m.sid, 'name', m.name),
    'team', jsonb_build_object('id', t.id, 'name', t.name));
end $$;

-- 조를 고른 학생에게 이미 등록된 조원 명단(빠른 재입장용)
create or replace function public.tp_team_members(p_code text, p_team_id text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  t public.tp_teams;
  v jsonb;
begin
  select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
  if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;
  select coalesce(jsonb_agg(jsonb_build_object('sid', sid, 'name', name, 'sidHint', right(sid, 4)) order by joined_at), '[]'::jsonb)
    into v from public.tp_members where team_id = t.id;
  return jsonb_build_object('ok', true, 'members', v);
end $$;

-- 교수자: 조원 한 명 삭제(그 조원의 기록·평가·보고서 포함)
create or replace function public.tp_delete_member(p_code text, p_pin text, p_team_id text, p_sid text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_sid  text := upper(btrim(coalesce(p_sid, '')));
  c public.tp_classes;
  t public.tp_teams;
  v_id uuid;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'pin_wrong'); end if;
  select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
  if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;

  select id into v_id from public.tp_members where team_id = t.id and upper(btrim(sid)) = v_sid limit 1;
  if v_id is null then return jsonb_build_object('ok', false, 'error', 'member_not_found'); end if;

  delete from public.tp_logs         where team_id = t.id and upper(btrim(sid)) = v_sid;
  delete from public.tp_evaluations  where team_id = t.id and (upper(btrim(from_sid)) = v_sid or upper(btrim(to_sid)) = v_sid);
  delete from public.tp_eval_attachments where team_id = t.id and upper(btrim(from_sid)) = v_sid;
  delete from public.tp_reports      where team_id = t.id and upper(btrim(sid)) = v_sid;
  delete from public.tp_discussions  where team_id = t.id and upper(btrim(created_by_sid)) = v_sid;
  delete from public.tp_decks        where team_id = t.id and upper(btrim(uploaded_by_sid)) = v_sid;
  delete from public.tp_members      where id = v_id;
  return jsonb_build_object('ok', true);
end $$;

-- 5. RPC — 수업 개설 / 입장 / 주간 기록
-- -----------------------------------------------------------------------------
--   주간 기록에 첨부(사진·파일) 인자를 더했으므로 예전 시그니처가 남아 있으면 지운다.
drop function if exists public.tp_save_log(text, text, text, text, int, text, text, text, text);
create or replace function public.tp_save_log(
  p_code text, p_team_id text, p_sid text, p_pin text, p_week int,
  p_role text default '', p_text text default '', p_link text default '', p_status text default 'doing',
  p_file_name text default '', p_mime text default '', p_size int default 0, p_data_url text default '')
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code,  '')));
  v_sid  text := trim(coalesce(p_sid, ''));
  v_status text := case when p_status in ('done','doing','todo') then p_status else 'doing' end;
  c public.tp_classes;
  t public.tp_teams;
  m public.tp_members;
  v_week int;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
  if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;
  select * into m from public.tp_members where team_id = t.id and sid = v_sid;
  if not found or m.pin_hash <> public.tp_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'login_fail');
  end if;
  if coalesce(p_data_url, '') <> '' and length(p_data_url) > 3000000 then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  v_week := greatest(1, least(c.weeks, coalesce(p_week, 1)));

  insert into public.tp_logs (class_code, team_id, sid, week, role, content, link, status,
                              file_name, mime, size_bytes, data_url, updated_at)
  values (v_code, t.id, v_sid, v_week, coalesce(p_role, ''), coalesce(p_text, ''), coalesce(p_link, ''), v_status,
          coalesce(p_file_name, ''), coalesce(p_mime, ''), coalesce(p_size, 0), coalesce(p_data_url, ''), now())
  on conflict (team_id, sid, week) do update
    set role = excluded.role, content = excluded.content, link = excluded.link,
        status = excluded.status, file_name = excluded.file_name, mime = excluded.mime,
        size_bytes = excluded.size_bytes, data_url = excluded.data_url, updated_at = now();

  return jsonb_build_object('ok', true, 'week', v_week);
end $$;

create or replace function public.tp_class_data(p_code text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  c public.tp_classes;
  v_teams jsonb; v_logs jsonb; v_tpls jsonb; v_reps jsonb; v_discs jsonb; v_decks jsonb;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;

  select coalesce(jsonb_agg(jsonb_build_object(
           'id', t.id, 'name', t.name,
           'members', coalesce((select jsonb_agg(jsonb_build_object('sid', m.sid, 'name', m.name)
                                  order by m.joined_at, m.name)
                                from public.tp_members m where m.team_id = t.id), '[]'::jsonb)
         ) order by t.created_at), '[]'::jsonb)
    into v_teams from public.tp_teams t where t.class_code = v_code;

  select coalesce(jsonb_agg(jsonb_build_object(
           'teamId', l.team_id, 'sid', l.sid, 'week', l.week,
           'role', coalesce(l.role, ''), 'text', coalesce(l.content, ''), 'link', coalesce(l.link, ''),
           'fileName', coalesce(l.file_name, ''), 'mime', coalesce(l.mime, ''),
           'size', coalesce(l.size_bytes, 0), 'dataUrl', coalesce(l.data_url, ''),
           'status', l.status, 'updatedAt', (extract(epoch from l.updated_at) * 1000)::bigint
         ) order by l.week, l.updated_at), '[]'::jsonb)
    into v_logs from public.tp_logs l where l.class_code = v_code;

  select coalesce(jsonb_agg(jsonb_build_object(
           'id', tpl.id, 'kind', tpl.kind, 'title', tpl.title, 'mode', tpl.mode,
           'text', coalesce(tpl.content, ''), 'link', coalesce(tpl.link, ''),
           'fileName', coalesce(tpl.file_name, ''), 'mime', coalesce(tpl.mime, ''),
           'size', coalesce(tpl.size_bytes, 0), 'dataUrl', coalesce(tpl.data_url, ''),
           'at', (extract(epoch from tpl.created_at) * 1000)::bigint
         ) order by tpl.created_at), '[]'::jsonb)
    into v_tpls from public.tp_templates tpl where tpl.class_code = v_code;

  select coalesce(jsonb_agg(jsonb_build_object(
           'teamId', r.team_id, 'sid', r.sid, 'week', r.week,
           'title', coalesce(r.title, ''), 'text', coalesce(r.content, ''), 'link', coalesce(r.link, ''),
           'fileName', coalesce(r.file_name, ''), 'mime', coalesce(r.mime, ''),
           'size', coalesce(r.size_bytes, 0), 'dataUrl', coalesce(r.data_url, ''),
           'at', (extract(epoch from r.updated_at) * 1000)::bigint
         ) order by r.week desc), '[]'::jsonb)
    into v_reps from public.tp_reports r where r.class_code = v_code;

  select coalesce(jsonb_agg(jsonb_build_object(
           'id', d.id, 'teamId', d.team_id, 'date', to_char(d.disc_date, 'YYYY-MM-DD'),
           'topic', d.topic, 'text', d.content, 'bySid', d.created_by_sid,
           'byName', coalesce(d.created_by_name, ''),
           'fileName', coalesce(d.file_name, ''), 'mime', coalesce(d.mime, ''),
           'size', coalesce(d.size_bytes, 0), 'dataUrl', coalesce(d.data_url, ''),
           'at', (extract(epoch from d.created_at) * 1000)::bigint
         ) order by d.disc_date desc, d.created_at desc), '[]'::jsonb)
    into v_discs from public.tp_discussions d where d.class_code = v_code;

  select coalesce(jsonb_agg(jsonb_build_object(
           'id', k.id, 'teamId', k.team_id, 'title', k.title, 'kind', k.kind,
           'link', coalesce(k.link, ''), 'fileName', coalesce(k.file_name, ''),
           'mime', coalesce(k.mime, ''), 'size', coalesce(k.size_bytes, 0),
           'dataUrl', coalesce(k.data_url, ''), 'bySid', k.uploaded_by_sid,
           'byName', coalesce(k.uploaded_by_name, ''),
           'at', (extract(epoch from k.created_at) * 1000)::bigint
         ) order by k.created_at desc), '[]'::jsonb)
    into v_decks from public.tp_decks k where k.class_code = v_code;

  return jsonb_build_object('ok', true, 'class', public.tp_class_json(c),
    'teams', v_teams, 'logs', v_logs, 'templates', v_tpls, 'reports', v_reps,
    'discussions', v_discs, 'decks', v_decks);
end $$;

create or replace function public.tp_save_report(
  p_code text, p_team_id text, p_sid text, p_pin text, p_week int,
  p_title text default '', p_text text default '', p_link text default '',
  p_file_name text default '', p_mime text default '', p_size int default 0, p_data_url text default '')
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_sid text := trim(coalesce(p_sid, ''));
  c public.tp_classes; t public.tp_teams; m public.tp_members; v_week int;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
  if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;
  select * into m from public.tp_members where team_id = t.id and sid = v_sid;
  if not found or m.pin_hash <> public.tp_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'login_fail');
  end if;
  if coalesce(p_data_url, '') <> '' and length(p_data_url) > 3000000 then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  v_week := greatest(1, least(c.weeks, coalesce(p_week, 1)));

  insert into public.tp_reports (class_code, team_id, sid, week, title, content, link, file_name, mime, size_bytes, data_url, updated_at)
  values (v_code, t.id, v_sid, v_week, left(coalesce(p_title, ''), 120), coalesce(p_text, ''),
          coalesce(p_link, ''), coalesce(p_file_name, ''), coalesce(p_mime, ''), coalesce(p_size, 0),
          coalesce(p_data_url, ''), now())
  on conflict (team_id, sid, week) do update
    set title = excluded.title, content = excluded.content, link = excluded.link,
        file_name = excluded.file_name, mime = excluded.mime, size_bytes = excluded.size_bytes,
        data_url = excluded.data_url, updated_at = now();

  return jsonb_build_object('ok', true);
end $$;

-- -----------------------------------------------------------------------------
-- 6. RPC — 평가 양식 / 조원평가 / 집계
-- -----------------------------------------------------------------------------
create or replace function public.tp_save_template(
  p_code text, p_pin text, p_kind text, p_title text, p_mode text,
  p_text text default '', p_link text default '', p_file_name text default '',
  p_mime text default '', p_size int default 0, p_data_url text default '')
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  c public.tp_classes;
  v_tpls jsonb;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'pin_wrong'); end if;
  if trim(coalesce(p_title, '')) = '' or coalesce(p_mode, '') not in ('file','link','text') then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if p_mode = 'file' and coalesce(p_data_url, '') = '' then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if p_mode = 'link' and trim(coalesce(p_link, '')) = '' then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if p_mode = 'text' and trim(coalesce(p_text, '')) = '' then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if length(coalesce(p_data_url, '')) > 3000000 then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;

  insert into public.tp_templates (class_code, kind, title, mode, content, link, file_name, mime, size_bytes, data_url)
  values (v_code, case when p_kind = 'peer' then 'peer' else 'mid' end, left(trim(p_title), 80), p_mode,
          coalesce(p_text, ''), coalesce(p_link, ''), coalesce(p_file_name, ''), coalesce(p_mime, ''),
          coalesce(p_size, 0), coalesce(p_data_url, ''));

  select coalesce(jsonb_agg(jsonb_build_object(
           'id', tpl.id, 'kind', tpl.kind, 'title', tpl.title, 'mode', tpl.mode,
           'text', coalesce(tpl.content, ''), 'link', coalesce(tpl.link, ''),
           'fileName', coalesce(tpl.file_name, ''), 'mime', coalesce(tpl.mime, ''),
           'size', coalesce(tpl.size_bytes, 0), 'dataUrl', coalesce(tpl.data_url, ''),
           'at', (extract(epoch from tpl.created_at) * 1000)::bigint
         ) order by tpl.created_at), '[]'::jsonb)
    into v_tpls from public.tp_templates tpl where tpl.class_code = v_code;

  return jsonb_build_object('ok', true, 'templates', v_tpls);
end $$;

create or replace function public.tp_delete_template(p_code text, p_pin text, p_id text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  c public.tp_classes;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'pin_wrong'); end if;
  delete from public.tp_templates tpl where tpl.class_code = v_code and tpl.id::text = coalesce(p_id, '');
  return jsonb_build_object('ok', true);
end $$;

create or replace function public.tp_save_eval(
  p_code text, p_team_id text, p_from_sid text, p_pin text, p_week int,
  p_ratings jsonb, p_attachment jsonb default null)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_from text := trim(coalesce(p_from_sid, ''));
  c public.tp_classes; t public.tp_teams; m public.tp_members;
  v_week int; v_inserted int := 0;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
  if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;
  select * into m from public.tp_members where team_id = t.id and sid = v_from;
  if not found or m.pin_hash <> public.tp_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'login_fail');
  end if;
  if p_ratings is null or jsonb_typeof(p_ratings) <> 'array' or jsonb_array_length(p_ratings) = 0 then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;

  v_week := greatest(1, least(c.weeks, coalesce(p_week, 1)));

  if exists (select 1 from public.tp_evaluations e
              where e.team_id = t.id and e.week = v_week and e.from_sid = v_from) then
    return jsonb_build_object('ok', false, 'error', 'eval_dup');
  end if;

  insert into public.tp_evaluations (class_code, team_id, week, from_sid, to_sid, scores, comment)
  select v_code, t.id, v_week, v_from, r."toSid",
         case when jsonb_typeof(r.scores) = 'object' then r.scores else '{}'::jsonb end,
         left(coalesce(r.comment, ''), 1000)
    from jsonb_to_recordset(p_ratings) as r("toSid" text, scores jsonb, comment text)
    join public.tp_members tm on tm.team_id = t.id and tm.sid = r."toSid"
   where r."toSid" is not null and r."toSid" <> v_from;

  get diagnostics v_inserted = row_count;
  if v_inserted = 0 then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;

  if p_attachment is not null
     and (coalesce(p_attachment->>'link', '') <> '' or coalesce(p_attachment->>'fileName', '') <> '') then
    if length(coalesce(p_attachment->>'dataUrl', '')) > 3000000 then
      return jsonb_build_object('ok', false, 'error', 'invalid');
    end if;
    insert into public.tp_eval_attachments (class_code, team_id, week, from_sid, link, file_name, mime, data_url)
    values (v_code, t.id, v_week, v_from,
            coalesce(p_attachment->>'link', ''), coalesce(p_attachment->>'fileName', ''),
            coalesce(p_attachment->>'mime', ''), coalesce(p_attachment->>'dataUrl', ''))
    on conflict (team_id, week, from_sid) do update
      set link = excluded.link, file_name = excluded.file_name, mime = excluded.mime, data_url = excluded.data_url;
  end if;

  return jsonb_build_object('ok', true, 'saved', v_inserted);
end $$;

create or replace function public.tp_eval_status(p_code text, p_team_id text, p_sid text, p_week int)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_submitted boolean;
  v_att jsonb;
begin
  select exists (select 1 from public.tp_evaluations e
                  where e.class_code = v_code and e.team_id::text = coalesce(p_team_id, '')
                    and e.from_sid = trim(coalesce(p_sid, '')) and e.week = coalesce(p_week, 1))
    into v_submitted;

  select jsonb_build_object('link', coalesce(a.link, ''), 'fileName', coalesce(a.file_name, ''),
                            'mime', coalesce(a.mime, ''), 'dataUrl', coalesce(a.data_url, ''))
    into v_att
    from public.tp_eval_attachments a
   where a.class_code = v_code and a.team_id::text = coalesce(p_team_id, '')
     and a.from_sid = trim(coalesce(p_sid, '')) and a.week = coalesce(p_week, 1);

  return jsonb_build_object('ok', true, 'submitted', coalesce(v_submitted, false),
                            'attachment', coalesce(v_att, 'null'::jsonb));
end $$;

create or replace function public.tp_eval_summary(p_code text, p_pin text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  c public.tp_classes;
  v_teams jsonb; v_subs jsonb; v_forms jsonb;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.tp_pin_hash(p_pin) then return jsonb_build_object('ok', false, 'error', 'pin_wrong'); end if;

  select coalesce(jsonb_agg(jsonb_build_object(
           'id', t.id, 'name', t.name,
           'members', coalesce((
             select jsonb_agg(jsonb_build_object(
                      'sid', m.sid, 'name', m.name,
                      'count', (select count(*) from public.tp_evaluations e
                                 where e.team_id = t.id and e.to_sid = m.sid),
                      'scores', coalesce((
                         select jsonb_object_agg(sub.k, sub.val)
                           from (
                             select elem->>'key' as k,
                                    coalesce(round(avg((e2.scores->>(elem->>'key'))::numeric), 1), 0) as val
                               from jsonb_array_elements(
                                      coalesce(nullif(c.eval_criteria, '[]'::jsonb), public.tp_default_criteria())
                                    ) as cr(elem)
                               left join public.tp_evaluations e2
                                 on e2.team_id = t.id and e2.to_sid = m.sid and (e2.scores ? (elem->>'key'))
                              group by elem->>'key'
                           ) sub
                      ), '{}'::jsonb),
                      'total', coalesce((
                         select round(avg(q.row_mean), 1)
                           from (select (select avg(x::numeric) from jsonb_each_text(e3.scores) as f(k, x)) as row_mean
                                   from public.tp_evaluations e3
                                  where e3.team_id = t.id and e3.to_sid = m.sid) q
                          where q.row_mean is not null
                      ), 0),
                      'comments', coalesce((
                         select jsonb_agg(jsonb_build_object('week', e4.week, 'text', e4.comment) order by e4.week)
                           from public.tp_evaluations e4
                          where e4.team_id = t.id and e4.to_sid = m.sid and coalesce(e4.comment, '') <> ''
                      ), '[]'::jsonb)
                    ) order by m.joined_at, m.name)
               from public.tp_members m where m.team_id = t.id
             ), '[]'::jsonb)
           ) order by t.created_at), '[]'::jsonb)
    into v_teams from public.tp_teams t where t.class_code = v_code;

  select coalesce(jsonb_agg(distinct jsonb_build_object('week', e.week, 'fromSid', e.from_sid)), '[]'::jsonb)
    into v_subs from public.tp_evaluations e where e.class_code = v_code;

  select coalesce(jsonb_agg(jsonb_build_object(
           'teamId', a.team_id, 'week', a.week, 'fromSid', a.from_sid,
           'fromName', coalesce((select m.name from public.tp_members m
                                  where m.team_id = a.team_id and m.sid = a.from_sid limit 1), ''),
           'link', coalesce(a.link, ''), 'fileName', coalesce(a.file_name, ''),
           'mime', coalesce(a.mime, ''), 'dataUrl', coalesce(a.data_url, ''),
           'at', (extract(epoch from a.created_at) * 1000)::bigint
         ) order by a.week desc), '[]'::jsonb)
    into v_forms from public.tp_eval_attachments a where a.class_code = v_code;

  return jsonb_build_object('ok', true, 'teams', v_teams, 'submissions', v_subs,
    'forms', v_forms, 'criteria', coalesce(nullif(c.eval_criteria, '[]'::jsonb), public.tp_default_criteria()));
end $$;

-- -----------------------------------------------------------------------------
-- 6b. RPC — 토론 기록 / 발표 자료
-- -----------------------------------------------------------------------------
drop function if exists public.tp_add_discussion(text, text, text, text, text, text, text);
create or replace function public.tp_add_discussion(
  p_code text, p_team_id text, p_sid text, p_pin text,
  p_date text default '', p_topic text default '', p_text text default '',
  p_file_name text default '', p_mime text default '', p_size int default 0, p_data_url text default '')
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_sid text := trim(coalesce(p_sid, ''));
  c public.tp_classes; t public.tp_teams; m public.tp_members; v_date date;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
  if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;
  select * into m from public.tp_members where team_id = t.id and sid = v_sid;
  if not found or m.pin_hash <> public.tp_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'login_fail');
  end if;
  if trim(coalesce(p_topic, '')) = '' or trim(coalesce(p_text, '')) = '' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if coalesce(p_data_url, '') <> '' and length(p_data_url) > 3000000 then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  v_date := case when coalesce(p_date, '') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then p_date::date else current_date end;

  insert into public.tp_discussions (class_code, team_id, disc_date, topic, content,
                                     created_by_sid, created_by_name,
                                     file_name, mime, size_bytes, data_url)
  values (v_code, t.id, v_date, left(trim(p_topic), 120), left(p_text, 4000), v_sid, m.name,
          coalesce(p_file_name, ''), coalesce(p_mime, ''), coalesce(p_size, 0), coalesce(p_data_url, ''));

  return jsonb_build_object('ok', true);
end $$;

create or replace function public.tp_delete_discussion(
  p_code text, p_team_id text, p_sid text, p_pin text, p_id text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_sid text := trim(coalesce(p_sid, ''));
  c public.tp_classes; t public.tp_teams; m public.tp_members; v_prof boolean := false;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  v_prof := (c.pin_hash = public.tp_pin_hash(p_pin));
  if not v_prof then
    select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
    if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;
    select * into m from public.tp_members where team_id = t.id and sid = v_sid;
    if not found or m.pin_hash <> public.tp_pin_hash(p_pin) then
      return jsonb_build_object('ok', false, 'error', 'login_fail');
    end if;
  end if;
  delete from public.tp_discussions d
   where d.class_code = v_code and d.id::text = coalesce(p_id, '')
     and (v_prof or d.created_by_sid = v_sid);
  return jsonb_build_object('ok', true);
end $$;

create or replace function public.tp_save_deck(
  p_code text, p_team_id text, p_sid text, p_pin text, p_title text, p_kind text,
  p_link text default '', p_file_name text default '', p_mime text default '',
  p_size int default 0, p_data_url text default '')
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_sid text := trim(coalesce(p_sid, ''));
  c public.tp_classes; t public.tp_teams; m public.tp_members;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
  if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;
  select * into m from public.tp_members where team_id = t.id and sid = v_sid;
  if not found or m.pin_hash <> public.tp_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'login_fail');
  end if;
  if trim(coalesce(p_title, '')) = '' then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if coalesce(p_data_url, '') = '' and trim(coalesce(p_link, '')) = '' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if length(coalesce(p_data_url, '')) > 3000000 then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;

  insert into public.tp_decks (class_code, team_id, title, kind, link, file_name, mime, size_bytes, data_url, uploaded_by_sid, uploaded_by_name)
  values (v_code, t.id, left(trim(p_title), 120), case when p_kind = 'final' then 'final' else 'mid' end,
          coalesce(p_link, ''), coalesce(p_file_name, ''), coalesce(p_mime, ''), coalesce(p_size, 0),
          coalesce(p_data_url, ''), v_sid, m.name);

  return jsonb_build_object('ok', true);
end $$;

create or replace function public.tp_delete_deck(
  p_code text, p_team_id text, p_sid text, p_pin text, p_id text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := upper(trim(coalesce(p_code, '')));
  v_sid text := trim(coalesce(p_sid, ''));
  c public.tp_classes; t public.tp_teams; m public.tp_members; v_prof boolean := false;
begin
  select * into c from public.tp_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  v_prof := (c.pin_hash = public.tp_pin_hash(p_pin));
  if not v_prof then
    select * into t from public.tp_teams where class_code = v_code and id::text = coalesce(p_team_id, '');
    if not found then return jsonb_build_object('ok', false, 'error', 'team_not_found'); end if;
    select * into m from public.tp_members where team_id = t.id and sid = v_sid;
    if not found or m.pin_hash <> public.tp_pin_hash(p_pin) then
      return jsonb_build_object('ok', false, 'error', 'login_fail');
    end if;
  end if;
  delete from public.tp_decks k
   where k.class_code = v_code and k.id::text = coalesce(p_id, '')
     and (v_prof or k.uploaded_by_sid = v_sid);
  return jsonb_build_object('ok', true);
end $$;

-- -----------------------------------------------------------------------------
-- 7. 실행 권한 — anon(브라우저)에서는 RPC만 호출 가능
-- -----------------------------------------------------------------------------
do $$
declare
  fn text;
  fns text[] := array[
    'public.tp_ping()',
    'public.tp_create_class(text,text,text,int,text,jsonb,text,text)',
    'public.tp_get_class(text)',
    'public.tp_auth_class(text,text)',
    'public.tp_set_week(text,text,int)',
    'public.tp_set_criteria(text,text,jsonb)',
    'public.tp_update_class_info(text,text,text,text,int,text,text,text)',
    'public.tp_create_team(text,text,text)',
    'public.tp_delete_team(text,text,text)',
    'public.tp_join(text,text,text,text,text,boolean)',
    'public.tp_team_members(text,text)',
    'public.tp_delete_member(text,text,text,text)',
    'public.tp_save_log(text,text,text,text,int,text,text,text,text)',
    'public.tp_class_data(text)',
    'public.tp_save_eval(text,text,text,text,int,jsonb,jsonb)',
    'public.tp_eval_status(text,text,text,int)',
    'public.tp_eval_summary(text,text)',
    'public.tp_save_template(text,text,text,text,text,text,text,text,text,int,text)',
    'public.tp_delete_template(text,text,text)',
    'public.tp_save_report(text,text,text,text,int,text,text,text,text,text,int,text)',
    'public.tp_add_discussion(text,text,text,text,text,text,text)',
    'public.tp_delete_discussion(text,text,text,text,text)',
    'public.tp_save_deck(text,text,text,text,text,text,text,text,text,int,text)',
    'public.tp_delete_deck(text,text,text,text,text)',
    'public.tp_pin_hash(text)',
    'public.tp_default_criteria()',
    'public.tp_class_json(public.tp_classes)',
    'public.tp_teams_json(text)'
  ];
begin
  foreach fn in array fns loop
    execute format('revoke all on function %s from public', fn);
    execute format('grant execute on function %s to anon, authenticated', fn);
  end loop;
end $$;

-- -----------------------------------------------------------------------------
-- 8. 확인
-- -----------------------------------------------------------------------------
-- select public.tp_ping();
-- select public.tp_get_class('DU2026-A');
