-- =============================================================================
-- 《권력·의무·자유》 과정평가 앱 — Supabase 스키마 (ys_pdf_*)
--   파일: sites/leeyongseung/apps/power-duty-freedom-supabase.sql
--   실행: Supabase Dashboard → SQL Editor → 이 파일 전체를 붙여넣고 Run (한 번만)
--         (다시 실행해도 안전하도록 작성했습니다. 기존 데이터는 지우지 않습니다.)
--
--   테이블
--     ys_pdf_classes   반(반 코드·이름·학기·교수자 PIN 해시)
--     ys_pdf_students  학생(반 코드·학번·이름)
--     ys_pdf_entries   학생 × 단원(권력 p / 의무 d / 자유 f) 4단계 궤적
--                      ① pre     {key, reason, confirmed, ...}  사전 입장·토론
--                      ② draft   {claim, evidence, rebuttal}     구조화 글쓰기 초고
--                      ③ defense {premise, counter, responsibility, procedure, life}  5대 질문 방어
--                      ④ revision{key, claim, evidence, rebuttal, changed, principle}  수정본·성찰
--                      comment / comment_at  교수자 코멘트
--     ys_pdf_history   단계별 저장 이력(궤적)
--
--   설계 요점
--     · 모든 읽기/쓰기는 아래 RPC(ys_pdf_*)로만. 테이블은 RLS를 켜고 공개 정책을 두지 않으며
--       anon/authenticated 의 테이블 권한도 회수했다. anon key가 공개되어 있어도
--       반 코드·학번·이름 일치와 교수자 PIN 검증을 거치는 함수만 실행된다(security definer).
--     · 교수자 PIN은 SHA-256 해시로만 저장한다(교실용 출입 열쇠).
--     · 기본 반 코드 PDF2026, 기본 교수자 비밀번호 5936(작업실 admin.html과 같은 번호).
--     · 클라이언트 호출: ${SUPABASE_URL}/rest/v1/rpc/<함수명> (pure fetch)
-- =============================================================================

create extension if not exists pgcrypto;

-- -----------------------------------------------------------------------------
-- 1. 테이블
-- -----------------------------------------------------------------------------
create table if not exists public.ys_pdf_classes (
  code       text primary key,
  name       text not null,
  semester   text default '',
  univ       text default '',
  prof_name  text default '',
  pin_hash   text not null,
  settings   jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.ys_pdf_students (
  id            uuid primary key default gen_random_uuid(),
  class_code    text not null references public.ys_pdf_classes(code) on update cascade on delete cascade,
  sid           text not null,
  name          text not null,
  created_at    timestamptz not null default now(),
  last_login_at timestamptz not null default now()
);
create unique index if not exists ys_pdf_students_class_sid_idx on public.ys_pdf_students (class_code, upper(btrim(sid)));
create index if not exists ys_pdf_students_class_name_idx on public.ys_pdf_students (class_code, name);

create table if not exists public.ys_pdf_entries (
  id          uuid primary key default gen_random_uuid(),
  class_code  text not null references public.ys_pdf_classes(code) on update cascade on delete cascade,
  student_id  uuid not null references public.ys_pdf_students(id) on delete cascade,
  unit        text not null check (unit in ('p','d','f')),
  pre         jsonb not null default '{}'::jsonb,
  draft       jsonb not null default '{}'::jsonb,
  defense     jsonb not null default '{}'::jsonb,
  revision    jsonb not null default '{}'::jsonb,
  comment     text default '',
  comment_at  timestamptz,
  updated_at  timestamptz not null default now(),
  unique (student_id, unit)
);
create index if not exists ys_pdf_entries_class_idx on public.ys_pdf_entries (class_code, unit);

create table if not exists public.ys_pdf_history (
  id          bigserial primary key,
  class_code  text not null references public.ys_pdf_classes(code) on update cascade on delete cascade,
  student_id  uuid not null references public.ys_pdf_students(id) on delete cascade,
  unit        text not null,
  stage       int  not null check (stage between 1 and 4),
  snapshot    jsonb not null default '{}'::jsonb,
  created_at  timestamptz not null default now()
);
create index if not exists ys_pdf_history_class_idx on public.ys_pdf_history (class_code, created_at desc);
create index if not exists ys_pdf_history_student_idx on public.ys_pdf_history (student_id, created_at desc);

alter table public.ys_pdf_classes  enable row level security;
alter table public.ys_pdf_students enable row level security;
alter table public.ys_pdf_entries  enable row level security;
alter table public.ys_pdf_history  enable row level security;

revoke all on public.ys_pdf_classes  from anon, authenticated;
revoke all on public.ys_pdf_students from anon, authenticated;
revoke all on public.ys_pdf_entries  from anon, authenticated;
revoke all on public.ys_pdf_history  from anon, authenticated;
revoke all on sequence public.ys_pdf_history_id_seq from anon, authenticated;

-- -----------------------------------------------------------------------------
-- 2. 내부 도우미
-- -----------------------------------------------------------------------------
create or replace function public.ys_pdf_pin_hash(p_pin text)
returns text language sql immutable as $$
  select encode(extensions.digest(convert_to(coalesce(p_pin, ''), 'UTF8'), 'sha256'), 'hex');
$$;

create or replace function public.ys_pdf_class_json(c public.ys_pdf_classes)
returns jsonb language sql immutable as $$
  select jsonb_build_object(
    'code', c.code, 'name', c.name,
    'semester', coalesce(c.semester, ''), 'univ', coalesce(c.univ, ''),
    'profName', coalesce(c.prof_name, ''),
    'settings', coalesce(c.settings, '{}'::jsonb),
    'updatedAt', (extract(epoch from c.updated_at) * 1000)::bigint
  );
$$;

create or replace function public.ys_pdf_entry_json(e public.ys_pdf_entries)
returns jsonb language sql immutable as $$
  select jsonb_build_object(
    'id', e.id, 'studentId', e.student_id, 'unit', e.unit,
    'pre', coalesce(e.pre, '{}'::jsonb),
    'draft', coalesce(e.draft, '{}'::jsonb),
    'defense', coalesce(e.defense, '{}'::jsonb),
    'revision', coalesce(e.revision, '{}'::jsonb),
    'comment', coalesce(e.comment, ''),
    'commentAt', case when e.comment_at is null then null else (extract(epoch from e.comment_at) * 1000)::bigint end,
    'updatedAt', (extract(epoch from e.updated_at) * 1000)::bigint
  );
$$;

create or replace function public.ys_pdf_clean_code(p text)
returns text language sql immutable as $$
  select upper(btrim(coalesce(p, '')));
$$;

-- -----------------------------------------------------------------------------
-- 3. RPC — 반(수업)
-- -----------------------------------------------------------------------------
drop function if exists public.ys_pdf_ping();
drop function if exists public.ys_pdf_create_class(text,text,text,text,text,text);
drop function if exists public.ys_pdf_get_class(text);
drop function if exists public.ys_pdf_auth_class(text,text);
drop function if exists public.ys_pdf_update_class(text,text,text,text,text,text,text,text);
drop function if exists public.ys_pdf_login(text,text,text);
drop function if exists public.ys_pdf_save_entry(text,text,text,text,int,jsonb);
drop function if exists public.ys_pdf_class_data(text,text);
drop function if exists public.ys_pdf_set_comment(text,text,uuid,text,text);
drop function if exists public.ys_pdf_delete_student(text,text,text);
drop function if exists public.ys_pdf_delete_entry(text,text,text,uuid,text);

create or replace function public.ys_pdf_ping()
returns jsonb language sql security definer set search_path = public, pg_temp as $$
  select jsonb_build_object('ok', true, 'mode', 'supabase', 'version', 1);
$$;

create or replace function public.ys_pdf_create_class(
  p_code text, p_name text, p_semester text default '', p_pin text default '',
  p_prof_name text default '', p_univ text default ''
)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  v_name text := trim(coalesce(p_name, ''));
  r public.ys_pdf_classes;
begin
  if v_code !~ '^[A-Z0-9_-]{2,24}$' or v_name = '' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if coalesce(p_pin, '') !~ '^[0-9]{4}$' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if exists (select 1 from public.ys_pdf_classes c where c.code = v_code) then
    return jsonb_build_object('ok', false, 'error', 'code_exists');
  end if;

  insert into public.ys_pdf_classes (code, name, semester, univ, prof_name, pin_hash)
  values (v_code, v_name, trim(coalesce(p_semester, '')), trim(coalesce(p_univ, '')),
          trim(coalesce(p_prof_name, '')), public.ys_pdf_pin_hash(p_pin))
  returning * into r;

  return jsonb_build_object('ok', true, 'class', public.ys_pdf_class_json(r));
end $$;

create or replace function public.ys_pdf_get_class(p_code text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  c public.ys_pdf_classes;
begin
  select * into c from public.ys_pdf_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  return jsonb_build_object('ok', true, 'class', public.ys_pdf_class_json(c),
    'studentCount', (select count(*) from public.ys_pdf_students s where s.class_code = v_code));
end $$;

create or replace function public.ys_pdf_auth_class(p_code text, p_pin text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  c public.ys_pdf_classes;
begin
  select * into c from public.ys_pdf_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.ys_pdf_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'pin_wrong');
  end if;
  return jsonb_build_object('ok', true, 'class', public.ys_pdf_class_json(c));
end $$;

create or replace function public.ys_pdf_update_class(
  p_code text, p_pin text, p_name text default '', p_semester text default '',
  p_prof_name text default '', p_univ text default '', p_new_code text default '', p_new_pin text default ''
)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  v_new_code text := public.ys_pdf_clean_code(p_new_code);
  c public.ys_pdf_classes;
  r public.ys_pdf_classes;
begin
  select * into c from public.ys_pdf_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.ys_pdf_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'pin_wrong');
  end if;
  if v_new_code <> '' and v_new_code <> v_code then
    if v_new_code !~ '^[A-Z0-9_-]{2,24}$' then
      return jsonb_build_object('ok', false, 'error', 'invalid');
    end if;
    if exists (select 1 from public.ys_pdf_classes x where x.code = v_new_code) then
      return jsonb_build_object('ok', false, 'error', 'code_exists');
    end if;
    update public.ys_pdf_classes set code = v_new_code where code = v_code;
    v_code := v_new_code;
  end if;
  if coalesce(p_new_pin, '') <> '' and coalesce(p_new_pin, '') !~ '^[0-9]{4}$' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;

  update public.ys_pdf_classes set
    name = case when trim(coalesce(p_name, '')) <> '' then trim(p_name) else name end,
    semester = case when p_semester is not null then trim(p_semester) else semester end,
    prof_name = case when p_prof_name is not null then trim(p_prof_name) else prof_name end,
    univ = case when p_univ is not null then trim(p_univ) else univ end,
    pin_hash = case when coalesce(p_new_pin, '') <> '' then public.ys_pdf_pin_hash(p_new_pin) else pin_hash end,
    updated_at = now()
  where code = v_code
  returning * into r;

  return jsonb_build_object('ok', true, 'class', public.ys_pdf_class_json(r));
end $$;

-- -----------------------------------------------------------------------------
-- 4. RPC — 학생 로그인 · 4단계 저장
-- -----------------------------------------------------------------------------
create or replace function public.ys_pdf_login(p_code text, p_sid text, p_name text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  v_sid  text := upper(btrim(coalesce(p_sid, '')));
  v_name text := trim(coalesce(p_name, ''));
  c public.ys_pdf_classes;
  s public.ys_pdf_students;
  v_entries jsonb;
begin
  select * into c from public.ys_pdf_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if v_sid = '' or length(v_sid) > 20 then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if v_name = '' or length(v_name) > 30 then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;

  select * into s from public.ys_pdf_students
   where class_code = v_code and upper(btrim(sid)) = v_sid
   order by created_at limit 1;

  if found then
    if lower(btrim(s.name)) <> lower(v_name) then
      return jsonb_build_object('ok', false, 'error', 'name_mismatch');
    end if;
    update public.ys_pdf_students set last_login_at = now() where id = s.id returning * into s;
  else
    insert into public.ys_pdf_students (class_code, sid, name)
    values (v_code, v_sid, v_name)
    returning * into s;
  end if;

  select coalesce(jsonb_agg(public.ys_pdf_entry_json(e) order by e.unit), '[]'::jsonb)
    into v_entries
    from public.ys_pdf_entries e where e.student_id = s.id;

  return jsonb_build_object('ok', true,
    'class', public.ys_pdf_class_json(c),
    'student', jsonb_build_object('id', s.id, 'sid', s.sid, 'name', s.name),
    'entries', v_entries);
end $$;

create or replace function public.ys_pdf_save_entry(
  p_code text, p_sid text, p_local_name text, p_unit text, p_stage int, p_data jsonb
)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  v_sid  text := upper(btrim(coalesce(p_sid, '')));
  v_name text := trim(coalesce(p_local_name, ''));
  v_unit text := lower(trim(coalesce(p_unit, '')));
  s public.ys_pdf_students;
  e public.ys_pdf_entries;
  v_data jsonb := coalesce(p_data, '{}'::jsonb);
begin
  if v_code = '' then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if v_unit not in ('p','d','f') then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if p_stage is null or p_stage < 1 or p_stage > 4 then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if jsonb_typeof(v_data) <> 'object' then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if length(v_data::text) > 40000 then return jsonb_build_object('ok', false, 'error', 'too_large'); end if;

  select * into s from public.ys_pdf_students
   where class_code = v_code and upper(btrim(sid)) = v_sid
   order by created_at limit 1;
  if not found then return jsonb_build_object('ok', false, 'error', 'student_not_found'); end if;
  if lower(btrim(s.name)) <> lower(v_name) then
    return jsonb_build_object('ok', false, 'error', 'name_mismatch');
  end if;

  v_data := v_data || jsonb_build_object('at', (extract(epoch from now()) * 1000)::bigint);

  insert into public.ys_pdf_entries (class_code, student_id, unit)
  values (v_code, s.id, v_unit)
  on conflict (student_id, unit) do nothing;

  update public.ys_pdf_entries set
    pre      = case when p_stage = 1 then v_data else pre end,
    draft    = case when p_stage = 2 then v_data else draft end,
    defense  = case when p_stage = 3 then v_data else defense end,
    revision = case when p_stage = 4 then v_data else revision end,
    updated_at = now()
  where student_id = s.id and unit = v_unit
  returning * into e;

  insert into public.ys_pdf_history (class_code, student_id, unit, stage, snapshot)
  values (v_code, s.id, v_unit, p_stage, v_data);

  return jsonb_build_object('ok', true, 'entry', public.ys_pdf_entry_json(e));
end $$;

-- -----------------------------------------------------------------------------
-- 5. RPC — 교수자 대시보드
-- -----------------------------------------------------------------------------
create or replace function public.ys_pdf_class_data(p_code text, p_pin text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  c public.ys_pdf_classes;
  v_students jsonb; v_entries jsonb; v_history jsonb;
begin
  select * into c from public.ys_pdf_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.ys_pdf_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'pin_wrong');
  end if;

  select coalesce(jsonb_agg(jsonb_build_object(
           'id', s.id, 'sid', s.sid, 'name', s.name,
           'createdAt', (extract(epoch from s.created_at) * 1000)::bigint,
           'lastLoginAt', (extract(epoch from s.last_login_at) * 1000)::bigint
         ) order by s.name, s.sid), '[]'::jsonb)
    into v_students
    from public.ys_pdf_students s where s.class_code = v_code;

  select coalesce(jsonb_agg(public.ys_pdf_entry_json(e) || jsonb_build_object('sid', s.sid, 'name', s.name)
         order by s.name, s.sid, e.unit), '[]'::jsonb)
    into v_entries
    from public.ys_pdf_entries e
    join public.ys_pdf_students s on s.id = e.student_id
   where e.class_code = v_code;

  select coalesce(jsonb_agg(jsonb_build_object(
           'studentId', h.student_id, 'unit', h.unit, 'stage', h.stage,
           'at', (extract(epoch from h.created_at) * 1000)::bigint
         ) order by h.created_at desc), '[]'::jsonb)
    into v_history
    from (select * from public.ys_pdf_history where class_code = v_code order by created_at desc limit 600) h;

  return jsonb_build_object('ok', true,
    'class', public.ys_pdf_class_json(c),
    'students', v_students, 'entries', v_entries, 'history', v_history);
end $$;

create or replace function public.ys_pdf_set_comment(
  p_code text, p_pin text, p_student_id uuid, p_unit text, p_comment text
)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  v_unit text := lower(trim(coalesce(p_unit, '')));
  c public.ys_pdf_classes;
  e public.ys_pdf_entries;
  v_text text := left(coalesce(p_comment, ''), 2000);
begin
  select * into c from public.ys_pdf_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.ys_pdf_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'pin_wrong');
  end if;
  if v_unit not in ('p','d','f') then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if not exists (select 1 from public.ys_pdf_students s where s.id = p_student_id and s.class_code = v_code) then
    return jsonb_build_object('ok', false, 'error', 'student_not_found');
  end if;

  insert into public.ys_pdf_entries (class_code, student_id, unit)
  values (v_code, p_student_id, v_unit)
  on conflict (student_id, unit) do nothing;

  update public.ys_pdf_entries set comment = v_text, comment_at = now(), updated_at = updated_at
   where student_id = p_student_id and unit = v_unit
  returning * into e;

  return jsonb_build_object('ok', true, 'entry', public.ys_pdf_entry_json(e));
end $$;

create or replace function public.ys_pdf_delete_student(p_code text, p_pin text, p_sid text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  v_sid  text := upper(btrim(coalesce(p_sid, '')));
  c public.ys_pdf_classes;
begin
  select * into c from public.ys_pdf_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.ys_pdf_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'pin_wrong');
  end if;
  delete from public.ys_pdf_students where class_code = v_code and upper(btrim(sid)) = v_sid;
  return jsonb_build_object('ok', true);
end $$;

create or replace function public.ys_pdf_delete_entry(p_code text, p_pin text, p_sid text, p_unit text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_code text := public.ys_pdf_clean_code(p_code);
  v_sid  text := upper(btrim(coalesce(p_sid, '')));
  v_unit text := lower(trim(coalesce(p_unit, '')));
  c public.ys_pdf_classes;
  v_id uuid;
begin
  select * into c from public.ys_pdf_classes where code = v_code;
  if not found then return jsonb_build_object('ok', false, 'error', 'class_not_found'); end if;
  if c.pin_hash <> public.ys_pdf_pin_hash(p_pin) then
    return jsonb_build_object('ok', false, 'error', 'pin_wrong');
  end if;
  select id into v_id from public.ys_pdf_students where class_code = v_code and upper(btrim(sid)) = v_sid limit 1;
  if v_id is null then return jsonb_build_object('ok', false, 'error', 'student_not_found'); end if;
  delete from public.ys_pdf_entries where student_id = v_id and unit = v_unit;
  delete from public.ys_pdf_history where student_id = v_id and unit = v_unit;
  return jsonb_build_object('ok', true);
end $$;

-- -----------------------------------------------------------------------------
-- 6. 기본 반 시드 (PDF2026 · 교수자 비밀번호 5936)
-- -----------------------------------------------------------------------------
insert into public.ys_pdf_classes (code, name, semester, univ, prof_name, pin_hash, settings)
values ('PDF2026', '《권력·의무·자유》 과정평가 수업', '2026-2학기', '대구대학교', '이용승',
        public.ys_pdf_pin_hash('5936'), '{"defaultRound":"pre"}'::jsonb)
on conflict (code) do nothing;

-- -----------------------------------------------------------------------------
-- 7. 실행 권한 — RPC만 anon/authenticated에 허용
-- -----------------------------------------------------------------------------
do $$
declare
  fn text;
  fns text[] := array[
    'public.ys_pdf_ping()',
    'public.ys_pdf_create_class(text,text,text,text,text,text)',
    'public.ys_pdf_get_class(text)',
    'public.ys_pdf_auth_class(text,text)',
    'public.ys_pdf_update_class(text,text,text,text,text,text,text,text)',
    'public.ys_pdf_login(text,text,text)',
    'public.ys_pdf_save_entry(text,text,text,text,int,jsonb)',
    'public.ys_pdf_class_data(text,text)',
    'public.ys_pdf_set_comment(text,text,uuid,text,text)',
    'public.ys_pdf_delete_student(text,text,text)',
    'public.ys_pdf_delete_entry(text,text,text,text)',
    'public.ys_pdf_pin_hash(text)',
    'public.ys_pdf_class_json(public.ys_pdf_classes)',
    'public.ys_pdf_entry_json(public.ys_pdf_entries)',
    'public.ys_pdf_clean_code(text)'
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
-- select public.ys_pdf_ping();
-- select public.ys_pdf_get_class('PDF2026');
