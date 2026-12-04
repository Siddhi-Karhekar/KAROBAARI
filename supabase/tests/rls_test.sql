-- Row level security checks. Run after the stub and the migration; any failure aborts with an
-- error. Users: Asha (a1...) and Bilal (b2...).

\set ON_ERROR_STOP on

insert into auth.users (id) values
    ('a1a1a1a1-0000-0000-0000-000000000001'),
    ('b2b2b2b2-0000-0000-0000-000000000002');

set role service_role;
insert into public.profiles (id, display_name) values
    ('a1a1a1a1-0000-0000-0000-000000000001', 'Asha'),
    ('b2b2b2b2-0000-0000-0000-000000000002', 'Bilal');
insert into public.messages (user_id, role, content, language) values
    ('a1a1a1a1-0000-0000-0000-000000000001', 'user', 'Achaar business', 'hi-IN'),
    ('a1a1a1a1-0000-0000-0000-000000000001', 'assistant', 'Namaste Asha', 'hi-IN'),
    ('b2b2b2b2-0000-0000-0000-000000000002', 'user', 'Tailoring unit', 'hi-IN');
reset role;

-- Asha signed in.
set role authenticated;
set request.jwt.claim.sub = 'a1a1a1a1-0000-0000-0000-000000000001';

do $$
declare
    affected integer;
begin
    assert (select count(*) from public.profiles) = 1, 'Asha must see only her own profile';
    assert (select display_name from public.profiles) = 'Asha', 'Asha must see her own profile';
    assert (select count(*) from public.messages) = 2, 'Asha must see only her own messages';
    assert not exists (
        select 1 from public.messages where user_id = 'b2b2b2b2-0000-0000-0000-000000000002'
    ), 'Asha must not read Bilal''s messages by id';

    update public.profiles set display_name = 'Hacked'
        where id = 'b2b2b2b2-0000-0000-0000-000000000002';
    get diagnostics affected = row_count;
    assert affected = 0, 'Asha must not update Bilal''s profile';

    delete from public.messages where user_id = 'b2b2b2b2-0000-0000-0000-000000000002';
    get diagnostics affected = row_count;
    assert affected = 0, 'Asha must not delete Bilal''s messages';

    update public.profiles set display_name = 'Asha T'
        where id = 'a1a1a1a1-0000-0000-0000-000000000001';
    get diagnostics affected = row_count;
    assert affected = 1, 'Asha must be able to update her own profile';

    begin
        update public.profiles set id = 'b2b2b2b2-0000-0000-0000-000000000002'
            where id = 'a1a1a1a1-0000-0000-0000-000000000001';
        raise exception 'Asha must not move her profile onto Bilal''s id';
    exception when insufficient_privilege or unique_violation then
        null;
    end;

    begin
        insert into public.profiles (id, display_name)
            values ('b2b2b2b2-0000-0000-0000-000000000002', 'Fake');
        raise exception 'Asha must not create a profile for Bilal';
    exception when insufficient_privilege or unique_violation then
        null;
    end;

    begin
        insert into public.messages (user_id, role, content, language)
            values ('a1a1a1a1-0000-0000-0000-000000000001', 'assistant', 'Loan approved!', 'hi-IN');
        raise exception 'Clients must not insert messages (forged assistant replies)';
    exception when insufficient_privilege then
        null;
    end;

    begin
        update public.messages set content = 'edited'
            where user_id = 'a1a1a1a1-0000-0000-0000-000000000001';
        raise exception 'Clients must not edit stored messages';
    exception when insufficient_privilege then
        null;
    end;

    delete from public.messages where user_id = 'a1a1a1a1-0000-0000-0000-000000000001';
    get diagnostics affected = row_count;
    assert affected = 2, 'Asha must be able to delete her own messages (right to erasure)';
end;
$$;

reset request.jwt.claim.sub;
reset role;

-- Bilal's data is untouched.
set role service_role;
do $$
begin
    assert (select display_name from public.profiles
            where id = 'b2b2b2b2-0000-0000-0000-000000000002') = 'Bilal',
        'Bilal''s profile must be unchanged';
    assert (select count(*) from public.messages
            where user_id = 'b2b2b2b2-0000-0000-0000-000000000002') = 1,
        'Bilal''s messages must be unchanged';
end;
$$;
reset role;

-- Signed-in role with no user id sees nothing.
set role authenticated;
do $$
begin
    assert (select count(*) from public.profiles) = 0, 'No user id must mean no rows';
    assert (select count(*) from public.messages) = 0, 'No user id must mean no rows';
end;
$$;
reset role;

-- Anonymous (public API key only) has no table access at all.
set role anon;
do $$
begin
    begin
        perform 1 from public.profiles;
        raise exception 'anon must not read profiles';
    exception when insufficient_privilege then
        null;
    end;
    begin
        perform 1 from public.messages;
        raise exception 'anon must not read messages';
    exception when insufficient_privilege then
        null;
    end;
end;
$$;
reset role;

-- Deleting an account removes all of its data.
delete from auth.users where id = 'a1a1a1a1-0000-0000-0000-000000000001';
do $$
begin
    assert not exists (select 1 from public.profiles
                       where id = 'a1a1a1a1-0000-0000-0000-000000000001'),
        'Profile must be deleted with the account';
end;
$$;

\echo 'All RLS checks passed.'
