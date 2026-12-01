"""What the media worker has in hand right now. Run by infra/deploy.sh inside
the running media-worker container, which holds the media role's connection
string; it never leaves the container:

    docker exec -i <worker> python -B - < infra/media_activity.py

Read-only. Prints one line per original under a live lease, with its stage,
progress and how long it has been at it, and nothing private: a short ID, no
title, path or key. Exits 0 when the worker holds nothing, 3 when it does, and
1 when the queue can't be read.
"""

import os
import sys

import psycopg

QUERY = """
select left(id::text, 8), state, progress,
       floor(extract(epoch from now() - updated_at) / 60)::int
from public.media_originals
where state in ('checking', 'converting', 'publishing', 'removing')
  and lease_expires_at > now()
order by updated_at
"""


def main() -> int:
    try:
        with psycopg.connect(
            os.environ["VELORAUG_MEDIA_DATABASE_URL"],
            options="-c default_transaction_read_only=on",
            connect_timeout=15,
        ) as conn:
            rows = conn.execute(QUERY).fetchall()
    except (KeyError, psycopg.Error) as error:
        print(f"Couldn't read the media queue ({type(error).__name__}).")
        return 1
    if not rows:
        print("The media worker holds nothing.")
        return 0
    for short_id, state, progress, minutes in rows:
        done = f" {progress}%" if progress is not None else ""
        print(f"{state}{done}: original {short_id}, for {minutes} min")
    return 3


if __name__ == "__main__":
    sys.exit(main())
