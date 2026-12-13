"""Record when each Snapshot was made; allow equal Snapshots in one Room.

A Room's Snapshots form a timeline: a capture reuses only the newest one when
it is equal, so an exact return to an earlier state makes a new Snapshot with
the same content. Existing Snapshots get 1970-01-01 plus one second per SQLite
rowid: they keep their publication order, sort before every new Snapshot, and
are plainly not real times.

Downgrade fails while a Room holds two equal Snapshots.

Revision ID: e5c1a7b3d920
Revises: d4b8e1f3a6c2
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

__all__ = [
    "branch_labels",
    "depends_on",
    "down_revision",
    "downgrade",
    "revision",
    "upgrade",
]

revision: str = "e5c1a7b3d920"
down_revision: str | Sequence[str] | None = "d4b8e1f3a6c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add `created_at`, numbered by rowid, and drop `uq_snapshot_content`."""
    snapshot = sa.table("snapshot", sa.column("created_at"))
    op.add_column(
        "snapshot", sa.Column("created_at", sa.String(), nullable=True)
    )
    # Before the batch below: rebuilding the table may renumber rowids.
    op.get_bind().execute(
        sa.update(snapshot).values(
            created_at=sa.func.strftime(
                "%Y-%m-%dT%H:%M:%S",
                sa.literal_column("rowid"),
                "unixepoch",
                type_=sa.String(),
            )
            + ".000000+00:00"
        )
    )
    with op.batch_alter_table("snapshot") as batch:
        batch.drop_constraint("uq_snapshot_content", type_="unique")
        batch.alter_column("created_at", nullable=False)
        batch.create_check_constraint(
            "ck_snapshot_created_at",
            sa.func.length(sa.column("created_at")) > 0,
        )


def downgrade() -> None:
    """Drop `created_at` and restore one Snapshot per content per Room."""
    with op.batch_alter_table("snapshot") as batch:
        batch.drop_constraint("ck_snapshot_created_at", type_="check")
        batch.drop_column("created_at")
        batch.create_unique_constraint(
            "uq_snapshot_content", ["room_id", "content_hash"]
        )
