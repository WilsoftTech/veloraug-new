-- Reuse, Phase 3: what sharing details and artwork saves.
-- Read-only: every query runs inside a read-only transaction, rolled back.
-- Run with the owner's or editor's connection string, for example:
--   psql "$DATABASE_URL" -f docs/manual-details/reuse-savings.sql

begin transaction read only;

-- 1. Titles sharing one set of details now.
select s.kind, s.title, s.details_from, count(*) as titles
from public.editions e
join public.sources s on s.id = e.source_id
where e.deleted_at is null and not e.test
group by s.id, s.kind, s.title, s.details_from
having count(*) > 1
order by titles desc, s.title;

-- 2. Posters and backdrops reused from another title, not uploaded again.
select
  count(*) filter (where e.poster_path like 'posters/%'
                     and split_part(e.poster_path, '/', 2) <> e.id::text)
    as reused_posters,
  count(*) filter (where e.backdrop_path like 'posters/%'
                     and split_part(e.backdrop_path, '/', 2) <> e.id::text)
    as reused_backdrops
from public.editions e
where e.deleted_at is null and not e.test;

-- 3. Uploads reuse could have saved: titles of the same kind whose details
-- have the same title (TMDB's or typed in), each with its own upload. The
-- first upload in each group is needed; the rest could have been reused.
with titles as (
  select e.kind,
         lower(regexp_replace(btrim(s.title), '\s+', ' ', 'g')) as film,
         e.poster_path like 'posters/%'
           and split_part(e.poster_path, '/', 2) = e.id::text as own_poster,
         e.backdrop_path like 'posters/%'
           and split_part(e.backdrop_path, '/', 2) = e.id::text as own_backdrop
  from public.editions e
  join public.sources s on s.id = e.source_id
  where e.deleted_at is null and not e.test
),
groups as (
  select kind, film, count(*) as titles,
         greatest(count(*) filter (where own_poster) - 1, 0) as posters,
         greatest(count(*) filter (where own_backdrop) - 1, 0) as backdrops
  from titles
  group by kind, film
  having count(*) > 1
)
select kind, film, titles, posters as avoidable_posters,
       backdrops as avoidable_backdrops
from groups
union all
select 'total', null, sum(titles), sum(posters), sum(backdrops)
from groups
order by 1 desc, 3 desc;

rollback;
