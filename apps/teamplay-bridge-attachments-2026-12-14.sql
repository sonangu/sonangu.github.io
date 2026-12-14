-- =============================================================================
-- 팀플 브리지 — 주간 활동·토론 기록 사진/파일 첨부 (2026-12-14)
--   파일: sites/leeyongseung/apps/teamplay-bridge-attachments-2026-12-14.sql
--   실행: Supabase Dashboard → SQL Editor (또는 Management API /database/query)
--   · 여러 번 실행해도 안전합니다. 기존 데이터는 지우거나 바꾸지 않습니다.
--   · tp_logs / tp_discussions 에 첨부 컬럼을 더하고(tp_reports 와 같은 구조),
--     tp_save_log · tp_add_discussion · tp_class_data 를 첨부 포함으로 바꿉니다.
-- =============================================================================

-- 1) 첨부 컬럼 ---------------------------------------------------------------
alter table public.tp_logs add column if not exists file_name  text default '';
alter table public.tp_logs add column if not exists mime       text default '';
alter table public.tp_logs add column if not exists size_bytes int  default 0;
alter table public.tp_logs add column if not exists data_url   text default '';

alter table public.tp_discussions add column if not exists file_name  text default '';
alter table public.tp_discussions add column if not exists mime       text default '';
alter table public.tp_discussions add column if not exists size_bytes int  default 0;
alter table public.tp_discussions add column if not exists data_url   text default '';

-- 2) tp_save_log — 첨부(사진·파일) 포함 저장 ---------------------------------
--    인자를 더하면 오버로드가 생기므로 예전 시그니처를 먼저 지운다.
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

-- 3) tp_class_data — 로그·토론에 첨부 정보 포함 ------------------------------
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

-- 4) tp_add_discussion — 토론 기록에 사진/파일 첨부 ---------------------------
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
