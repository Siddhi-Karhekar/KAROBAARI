-- Karobaari initial schema.
-- Every table has row level security enabled and forced. Founders can only see and change
-- their own rows. Chat messages are written only by the backend (service role), so a client
-- can never insert a fake "assistant" message.

create table public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    display_name text check (char_length(display_name) <= 80),
    preferred_language text not null default 'hi-IN'
        check (preferred_language in ('hi-IN', 'ta-IN', 'en-IN')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table public.messages (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    role text not null check (role in ('user', 'assistant')),
    content text not null check (char_length(content) between 1 and 10000),
    language text not null check (language in ('hi-IN', 'ta-IN', 'en-IN')),
    created_at timestamptz not null default now()
);

create index messages_user_id_created_at_idx on public.messages (user_id, created_at desc);

create function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at := now();
    return new;
end;
$$;

create trigger profiles_set_updated_at
    before update on public.profiles
    for each row execute function public.set_updated_at();

alter table public.profiles enable row level security;
alter table public.profiles force row level security;
alter table public.messages enable row level security;
alter table public.messages force row level security;

revoke all on table public.profiles from anon, authenticated;
revoke all on table public.messages from anon, authenticated;
grant select, insert, update, delete on table public.profiles to authenticated;
grant select, delete on table public.messages to authenticated;

create policy "profiles_select_own" on public.profiles
    for select to authenticated
    using ((select auth.uid()) = id);

create policy "profiles_insert_own" on public.profiles
    for insert to authenticated
    with check ((select auth.uid()) = id);

create policy "profiles_update_own" on public.profiles
    for update to authenticated
    using ((select auth.uid()) = id)
    with check ((select auth.uid()) = id);

create policy "profiles_delete_own" on public.profiles
    for delete to authenticated
    using ((select auth.uid()) = id);

create policy "messages_select_own" on public.messages
    for select to authenticated
    using ((select auth.uid()) = user_id);

create policy "messages_delete_own" on public.messages
    for delete to authenticated
    using ((select auth.uid()) = user_id);
