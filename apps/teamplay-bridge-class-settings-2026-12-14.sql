-- =============================================================================
-- 팀플 브리지 — 수업 설정(수업 정보) 수정 RPC 추가
--   파일: sites/leeyongseung/apps/teamplay-bridge-class-settings-2026-12-14.sql
--   대상: Supabase 프로젝트 hwkpqlninxxgogxeyeub (teamplay-bridge)
--   실행: Supabase SQL Editor에 이 파일을 붙여넣고 Run (한 번만).
--         다시 실행해도 안전합니다(create or replace).
--   내용: 교수자가 수업명·대학명·담당 교수명·학기·총 주차를 고치고,
--         원하면 관리 PIN(4자리)을 새로 바꿀 수 있는 함수 tp_update_class_info.
--   주의: PIN을 바꾸면 이전 PIN으로는 교수자 화면에 들어올 수 없습니다.
-- =============================================================================

drop function if exists public.tp_update_class_info(text,text,text,text,int,text,text,text);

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

-- 실행 권한: anon(브라우저)은 RPC만 호출 가능
revoke all on function public.tp_update_class_info(text,text,text,text,int,text,text,text) from public;
grant execute on function public.tp_update_class_info(text,text,text,text,int,text,text,text) to anon, authenticated;

-- 확인:
-- select public.tp_update_class_info('DU-LYS-POWER','1234','권력·의무·자유 세미나','2026-1학기',15,'대구대학교','이용승','');
