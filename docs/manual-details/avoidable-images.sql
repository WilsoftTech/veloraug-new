-- The images reuse could have saved uploading: one R2 path a line.
-- Read-only, as reuse-savings.sql. Run with -qAt to get bare paths:
--   psql "$DATABASE_URL" -qAt -f docs/manual-details/avoidable-images.sql > avoidable.txt

begin transaction read only;

with titles as (
  select e.kind, e.created_at, e.poster_path, e.backdrop_path, e.id,
         lower(regexp_replace(btrim(s.title), '\s+', ' ', 'g')) as film
  from public.editions e
  join public.sources s on s.id = e.source_id
  where e.deleted_at is null and not e.test
),
own as (
  select kind, film, 'poster' as image, created_at, poster_path as path
  from titles
  where poster_path like 'posters/%'
    and split_part(poster_path, '/', 2) = id::text
  union all
  select kind, film, 'backdrop', created_at, backdrop_path from titles
  where backdrop_path like 'posters/%'
    and split_part(backdrop_path, '/', 2) = id::text
),
ranked as (
  select path, row_number() over (
           partition by kind, film, image order by created_at) as n
  from own
)
select path from ranked where n > 1 order by path;

rollback;
