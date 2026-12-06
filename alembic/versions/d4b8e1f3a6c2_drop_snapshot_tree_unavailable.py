"""Stop recording why a Snapshot's tree could not be stored.

Only a structure request stores a tree now, and its failure is that request's
error. A Snapshot that recorded a reason records no tree afterwards, so the
next structure request tries to store it again. Downgrade restores the empty
relation.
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

revision: str = "d4b8e1f3a6c2"
down_revision: str | Sequence[str] | None = "a7d3c9e15f28"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop the recorded reasons."""
    op.drop_table("snapshot_tree_unavailable")


def downgrade() -> None:
    """Recreate the reasons relation, empty."""
    op.create_table(
        "snapshot_tree_unavailable",
        sa.Column("snapshot_id", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.CheckConstraint(
            "length(reason) > 0", name="ck_snapshot_tree_unavailable_reason"
        ),
        sa.ForeignKeyConstraint(["snapshot_id"], ["snapshot.id"]),
        sa.PrimaryKeyConstraint("snapshot_id"),
    )
