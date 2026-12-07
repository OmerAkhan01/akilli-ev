-- Akıllı Ev — Supabase (PostgreSQL) şeması
-- Kullanım: Supabase paneli -> SQL Editor -> bu dosyanın tamamını yapıştırıp Run.
-- Tablolar yerel SQLite şemasıyla birebir aynı alanlara sahiptir (core/database.py).
-- NOT: Giriş (Supabase Auth) ve çoklu ev eklenince her tabloya home_id uuid + RLS politikası eklenecek.

create table if not exists devices (
  id bigserial primary key, name text not null, type text not null,
  state text not null default 'off', room text, ha_entity_id text);
create table if not exists device_logs (
  id bigserial primary key, device_id bigint not null references devices(id) on delete cascade,
  new_state text not null, source text not null, changed_at timestamptz not null default now());
create table if not exists sensor_readings (
  id bigserial primary key, sensor_type text not null, value double precision not null,
  unit text, recorded_at timestamptz not null default now());
create table if not exists rules (
  id bigserial primary key, sensor_type text not null, operator text not null, threshold double precision not null,
  target_device_id bigint not null references devices(id) on delete cascade, action text not null, enabled boolean not null default true);
create table if not exists reminders (
  id bigserial primary key, title text not null, schedule text not null, last_done timestamptz, enabled boolean not null default true);
create table if not exists app_config (key text primary key, value text);

create table if not exists children (
  id bigserial primary key, name text not null, device_name text, daily_limit_min int not null default 180);
create table if not exists app_usage (
  id bigserial primary key, child_id bigint not null references children(id) on delete cascade,
  app_name text not null, category text, minutes int not null, used_on date not null);

create table if not exists expenses (
  id bigserial primary key, title text not null, amount numeric(12,2) not null,
  category text not null default 'diğer', spent_on date not null, source text not null default 'manual');

create table if not exists events (
  id bigserial primary key, type text not null, payload jsonb, created_at timestamptz not null default now());
create table if not exists notifications (
  id bigserial primary key, title text not null, body text, level text not null default 'info',
  alert_id bigint, created_at timestamptz not null default now(), is_read boolean not null default false);
create table if not exists alerts (
  id bigserial primary key, type text not null, message text, status text not null default 'active',
  is_test boolean not null default false, source text not null default 'manual',
  created_at timestamptz not null default now(), resolved_at timestamptz);
create table if not exists emergency_contacts (
  id bigserial primary key, name text not null, phone text, email text, relation text, priority int not null default 1);
create table if not exists quake_seen (id text primary key);

create table if not exists family_members (
  id bigserial primary key, name text not null, role text not null default 'parent',
  status text not null default 'unknown', status_at timestamptz);
create table if not exists family_messages (
  id bigserial primary key, member_id bigint references family_members(id) on delete set null,
  author text not null, body text not null, kind text not null default 'chat', created_at timestamptz not null default now());
create table if not exists family_items (
  id bigserial primary key, kind text not null, title text not null, assignee text,
  done boolean not null default false, created_at timestamptz not null default now());
create table if not exists family_events (
  id bigserial primary key, title text not null, starts_on date not null, starts_at text, note text);

-- Güvenlik: RLS açık; politika yokken anon anahtar hiçbir veriyi okuyamaz.
-- Backend, service_role anahtarıyla bağlanır (anahtar yalnızca backend/.env içinde durur).
do $$ declare t text; begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table %I enable row level security', t);
  end loop; end $$;
