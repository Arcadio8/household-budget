create extension if not exists pgcrypto with schema extensions;

create table if not exists public.households (
    id uuid primary key default gen_random_uuid(),
    name text not null default 'My household' check (length(name) between 1 and 80),
    created_at timestamptz not null default now()
);

create table if not exists public.household_members (
    household_id uuid not null references public.households(id) on delete cascade,
    user_id uuid not null references auth.users(id) on delete cascade,
    created_at timestamptz not null default now(),
    primary key (household_id, user_id),
    constraint household_members_one_household_per_user unique (user_id)
);

create or replace function public.is_household_member(target_household_id uuid)
returns boolean
language sql
stable
security definer
set search_path = pg_catalog, public
as $$
    select exists (
        select 1
        from public.household_members as membership
        where membership.household_id = target_household_id
          and membership.user_id = auth.uid()
    );
$$;

revoke all on function public.is_household_member(uuid) from public, anon;
grant execute on function public.is_household_member(uuid) to authenticated;

create or replace function public.ensure_my_household()
returns uuid
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
    current_user_id uuid := auth.uid();
    result_household_id uuid;
begin
    if current_user_id is null then
        raise exception 'Authentication required' using errcode = '28000';
    end if;

    select membership.household_id into result_household_id
    from public.household_members as membership
    where membership.user_id = current_user_id;

    if result_household_id is not null then
        return result_household_id;
    end if;

    insert into public.households (name) values ('My household')
    returning id into result_household_id;
    begin
        insert into public.household_members (household_id, user_id)
        values (result_household_id, current_user_id);
    exception when unique_violation then
        select membership.household_id into result_household_id
        from public.household_members as membership
        where membership.user_id = current_user_id;
    end;
    return result_household_id;
end;
$$;

revoke all on function public.ensure_my_household() from public, anon;
grant execute on function public.ensure_my_household() to authenticated;

create table if not exists public.accounts (
    id uuid primary key default gen_random_uuid(),
    household_id uuid not null references public.households(id) on delete cascade,
    name text not null check (length(btrim(name)) between 1 and 80),
    account_type text not null check (account_type in ('checking', 'savings', 'cash', 'credit', 'other')),
    opening_balance numeric(14, 2) not null default 0,
    created_at timestamptz not null default now(),
    unique (id, household_id)
);

alter table public.accounts
    add column if not exists opening_balance numeric(14, 2) not null default 0;

create unique index if not exists accounts_household_name_unique
    on public.accounts (household_id, lower(name));

create table if not exists public.transactions (
    id uuid primary key default gen_random_uuid(),
    household_id uuid not null references public.households(id) on delete cascade,
    kind text not null check (kind in ('expense', 'income', 'transfer')),
    amount numeric(14, 2) not null check (amount > 0),
    description text not null default '' check (length(description) <= 240),
    occurred_on date not null default current_date,
    from_account_id uuid,
    to_account_id uuid,
    created_at timestamptz not null default now(),
    constraint transactions_source_account_same_household
        foreign key (from_account_id, household_id)
        references public.accounts(id, household_id) on delete restrict,
    constraint transactions_destination_account_same_household
        foreign key (to_account_id, household_id)
        references public.accounts(id, household_id) on delete restrict,
    constraint transactions_accounts_match_kind check (
        (kind = 'expense' and from_account_id is not null and to_account_id is null)
        or (kind = 'income' and from_account_id is null and to_account_id is not null)
        or (kind = 'transfer' and from_account_id is not null and to_account_id is not null
            and from_account_id <> to_account_id)
    )
);

create index if not exists transactions_household_date_idx
    on public.transactions (household_id, occurred_on desc);

create table if not exists public.categories (
    id uuid primary key default gen_random_uuid(),
    household_id uuid not null references public.households(id) on delete cascade,
    name text not null check (length(btrim(name)) between 1 and 80),
    kind text not null check (kind in ('expense', 'income')),
    created_at timestamptz not null default now(),
    unique (id, household_id)
);
create unique index if not exists categories_household_kind_name_unique on public.categories (household_id, kind, lower(name));
create table if not exists public.subcategories (
    id uuid primary key default gen_random_uuid(),
    household_id uuid not null references public.households(id) on delete cascade,
    category_id uuid not null,
    name text not null check (length(btrim(name)) between 1 and 80),
    created_at timestamptz not null default now(),
    unique (id, household_id),
    foreign key (category_id, household_id) references public.categories(id, household_id) on delete cascade,
    unique (category_id, name)
);
create unique index if not exists subcategories_category_name_unique on public.subcategories (category_id, lower(name));
alter table public.transactions add column if not exists category_id uuid;
alter table public.transactions add column if not exists subcategory_id uuid;
alter table public.transactions drop constraint if exists transactions_category_fk;
alter table public.transactions add constraint transactions_category_fk
    foreign key (category_id, household_id) references public.categories(id, household_id) on delete set null;
alter table public.transactions drop constraint if exists transactions_subcategory_fk;
alter table public.transactions add constraint transactions_subcategory_fk
    foreign key (subcategory_id, household_id) references public.subcategories(id, household_id) on delete set null;
alter table public.transactions drop constraint if exists transactions_category_kind_check;
alter table public.transactions add constraint transactions_category_kind_check check (
    (kind = 'transfer' and category_id is null and subcategory_id is null)
    or (kind in ('expense', 'income'))
);

alter table public.households enable row level security;
alter table public.household_members enable row level security;
alter table public.accounts enable row level security;
alter table public.transactions enable row level security;
alter table public.categories enable row level security;
alter table public.subcategories enable row level security;

drop policy if exists households_read_member on public.households;
create policy households_read_member on public.households
    for select to authenticated using (public.is_household_member(id));

drop policy if exists memberships_read_self on public.household_members;
create policy memberships_read_self on public.household_members
    for select to authenticated using (user_id = (select auth.uid()));

drop policy if exists accounts_member_access on public.accounts;
create policy accounts_member_access on public.accounts
    for all to authenticated
    using (public.is_household_member(household_id))
    with check (public.is_household_member(household_id));

drop policy if exists transactions_member_access on public.transactions;
create policy transactions_member_access on public.transactions
    for all to authenticated
    using (public.is_household_member(household_id))
    with check (public.is_household_member(household_id));
drop policy if exists categories_member_access on public.categories;
create policy categories_member_access on public.categories for all to authenticated using (public.is_household_member(household_id)) with check (public.is_household_member(household_id));
drop policy if exists subcategories_member_access on public.subcategories;
create policy subcategories_member_access on public.subcategories for all to authenticated using (public.is_household_member(household_id)) with check (public.is_household_member(household_id));

revoke all on public.households, public.household_members,
    public.accounts, public.transactions, public.categories, public.subcategories from anon, authenticated;
grant select on public.households, public.household_members to authenticated;
grant select, insert, update, delete on public.accounts, public.transactions to authenticated;
grant select, insert, update, delete on public.categories, public.subcategories to authenticated;
