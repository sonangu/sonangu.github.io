-- ============================================================
-- 이용승 교수님 논문 공유 홈페이지 — Supabase 스키마 (2026-12-18 개정)
--
--   읽기: 누구나(anon) / 쓰기: 관리자(ys_admins 테이블에 등록된 이메일)만
--
-- 2026-11-21 초안을 새 홈페이지 구조에 맞춰 고쳤다.
--   · 논문·저서를 ys_publications 한 표로 합친다 — 사이트의 data/publications.json과
--     1:1로 대응한다(kind = article | brief | book | review | dissertation).
--   · 연구노트·추천 글(큐레이션)은 ys_curations — data/curations.json과 대응한다.
--   · 숨김(hidden)·순서(sort)로 홈페이지 노출을 정한다.
--   · 새 프로젝트를 따로 만들지 못해 기존 teamplay-bridge 프로젝트(public 스키마)에
--     공존하므로, teamplay-bridge의 tp_* 테이블과 겹치지 않게 ys_ 접두사를 붙인다.
-- ============================================================

-- ---------- 관리자 명단 ----------
create table if not exists public.ys_admins (
  email      text primary key,
  name       text,
  created_at timestamptz not null default now()
);

create or replace function public.ys_is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (
    select 1 from public.ys_admins a
    where lower(a.email) = lower(coalesce(auth.jwt() ->> 'email', ''))
  );
$$;

grant execute on function public.ys_is_admin() to anon, authenticated;

-- ---------- 논문 · 이슈브리프 · 저서 · 서평 · 박사학위논문 ----------
create table if not exists public.ys_publications (
  id               text primary key,                 -- 예: 2026-poly-convivialism
  kind             text not null default 'article',  -- article | brief | book | review | dissertation
  year             int  not null,
  month            int,
  grade            text,                             -- KCI 등재 | 일반논문 | 저서(공저) …
  t                text not null,                    -- 한국어 제목
  te               text,                             -- 영문 제목
  t_zh             text,                             -- 중문 제목
  a                text[] not null default '{}',     -- 저자
  v                text,                             -- 학술지·출판사(한글)
  ve               text,                             -- 학술지·출판사(영문)
  vol              text,
  pages            text,
  doi              text,
  kci              text,                             -- KCI artiId
  dbpia            text,
  isbn             text,
  riss             text,
  abs              text,                             -- 한국어 초록
  abs_en           text,                             -- 영문 초록
  abs_zh           text,                             -- 중문 초록
  langs            text[] not null default '{ko}',   -- 원문·번역 보유 언어
  pdf_url          text,                             -- 국문 PDF
  pdf_en_url       text,                             -- 영문 PDF
  pdf_zh_url       text,                             -- 중문 PDF
  cover            text,                             -- 표지 이미지
  slides_pdf       text,                             -- 발표자료 PDF
  slides_url       text,                             -- 발표자료 외부 링크
  pin_bottom       boolean not null default false,   -- 연도와 무관하게 맨 아래 고정
  no_zh            boolean not null default false,
  pdf_ko_trans     boolean not null default false,
  pdf_en_original  boolean not null default false,
  pdf_en_trans     boolean not null default false,
  pdf_zh_trans     boolean not null default false,
  extra            jsonb not null default '{}'::jsonb,  -- 그 밖의 원본 필드 보존
  hidden           boolean not null default false,   -- true 면 홈페이지에서 숨김
  sort             int not null default 0,           -- 작을수록 위
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);

-- ---------- 연구노트 · 추천 글(큐레이션) ----------
create table if not exists public.ys_curations (
  id         text primary key,
  date       text,                                   -- 게시·선별 날짜(예: 2026-12-16)
  lang       text,                                   -- 원문 언어 배지(ko/en/zh)
  source     jsonb not null default '{}'::jsonb,     -- {ko,en,zh} 또는 문자열
  title      jsonb not null default '{}'::jsonb,
  url        text,
  url_en     text,
  cta        jsonb not null default '{}'::jsonb,
  quote      jsonb not null default '{}'::jsonb,
  note       jsonb not null default '{}'::jsonb,
  tags       jsonb not null default '[]'::jsonb,
  author     jsonb not null default '{}'::jsonb,
  extra      jsonb not null default '{}'::jsonb,
  hidden     boolean not null default false,
  sort       int not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- ---------- updated_at 자동 갱신 ----------
create or replace function public.ys_touch_updated_at() returns trigger
language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists trg_ys_pubs_touch on public.ys_publications;
create trigger trg_ys_pubs_touch before update on public.ys_publications
  for each row execute function public.ys_touch_updated_at();

drop trigger if exists trg_ys_curations_touch on public.ys_curations;
create trigger trg_ys_curations_touch before update on public.ys_curations
  for each row execute function public.ys_touch_updated_at();

-- ---------- RLS ----------
alter table public.ys_admins       enable row level security;
alter table public.ys_publications enable row level security;
alter table public.ys_curations    enable row level security;

-- ys_admins: 관리자 본인만 조회 가능(이메일 명단 자체는 비공개)
drop policy if exists ys_admins_read on public.ys_admins;
create policy ys_admins_read on public.ys_admins for select to authenticated
  using (public.ys_is_admin());

-- ys_publications
drop policy if exists ys_pubs_read on public.ys_publications;
create policy ys_pubs_read on public.ys_publications for select to anon, authenticated using (true);
drop policy if exists ys_pubs_insert on public.ys_publications;
create policy ys_pubs_insert on public.ys_publications for insert to authenticated with check (public.ys_is_admin());
drop policy if exists ys_pubs_update on public.ys_publications;
create policy ys_pubs_update on public.ys_publications for update to authenticated using (public.ys_is_admin()) with check (public.ys_is_admin());
drop policy if exists ys_pubs_delete on public.ys_publications;
create policy ys_pubs_delete on public.ys_publications for delete to authenticated using (public.ys_is_admin());

-- ys_curations
drop policy if exists ys_cur_read on public.ys_curations;
create policy ys_cur_read on public.ys_curations for select to anon, authenticated using (true);
drop policy if exists ys_cur_insert on public.ys_curations;
create policy ys_cur_insert on public.ys_curations for insert to authenticated with check (public.ys_is_admin());
drop policy if exists ys_cur_update on public.ys_curations;
create policy ys_cur_update on public.ys_curations for update to authenticated using (public.ys_is_admin()) with check (public.ys_is_admin());
drop policy if exists ys_cur_delete on public.ys_curations;
create policy ys_cur_delete on public.ys_curations for delete to authenticated using (public.ys_is_admin());

-- ---------- 권한 ----------
revoke all on public.ys_publications, public.ys_curations, public.ys_admins from anon, authenticated;
grant select on public.ys_publications, public.ys_curations to anon, authenticated;
grant insert, update, delete on public.ys_publications, public.ys_curations to authenticated;
grant select on public.ys_admins to authenticated;
