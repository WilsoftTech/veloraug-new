"""An age rating for each source title, set by an admin.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-02

Who the title is suitable for: all ages, or 7, 13, 16 or 18 and over. It
belongs to the film or series, so it is kept with the source and every VJ's
edition of it shows the same one.

It is never TMDB's: an admin sets it, for typed-in details and TMDB's alike,
and TMDB's refresh and its 180-day clearing don't touch it. The API's role
can't change it either, only read it, as the rest of the source.
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

UPGRADE = [
    """
    alter table public.sources
      add column age_rating text
        check (age_rating in ('all', '7', '13', '16', '18'))
    """,
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = [
    "alter table public.sources drop column age_rating",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
