"""Record the complete tree capture stores for each Snapshot.

A Snapshot now names the one side whose complete tree lies in the shared tree
store, or why no tree could be stored. Existing Snapshots get neither row:
their trees were never stored, so they read as having none and are never
reused, because Snapshot equality moved to a new hash domain.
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

revision: str = "3c7e5a9d1f62"
down_revision: str | Sequence[str] | None = "5b8e2d7c4a91"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the tree relations."""
    op.create_table(
        "snapshot_tree",
        sa.Column("snapshot_id", sa.String(length=32), nullable=False),
        sa.Column("side", sa.String(), nullable=False),
        sa.Column("tree_key", sa.LargeBinary(length=32), nullable=False),
        sa.CheckConstraint(
            "length(tree_key) = 32", name="ck_snapshot_tree_key"
        ),
        sa.ForeignKeyConstraint(["snapshot_id"], ["snapshot.id"]),
        sa.PrimaryKeyConstraint("snapshot_id"),
    )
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


def downgrade() -> None:
    """Drop the tree relations; stored trees stay on disk unreferenced."""
    op.drop_table("snapshot_tree_unavailable")
    op.drop_table("snapshot_tree")
