"""Stop storing the region a Thread was written in.

A Thread's origin lines and its origin Snapshot's bytes never change, so the
region holding those lines is found again whenever a later Snapshot places
the Thread. The stored copy, on a Thread origin and on a reply's first piece,
is dropped.

Revision ID: a9c4e7d1b352
Revises: f1d2c8a4b6e7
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

revision: str = "a9c4e7d1b352"
down_revision: str | Sequence[str] | None = "f1d2c8a4b6e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop `private_locator` from placements and pieces."""
    with op.batch_alter_table("review_thread_placement") as batch:
        batch.drop_column("private_locator")
    with op.batch_alter_table("review_piece") as batch:
        batch.drop_constraint("ck_review_piece_locator", type_="check")
        batch.drop_column("private_locator")


def downgrade() -> None:
    """Restore the columns, refusing while anything needed their content.

    The earlier revision reads stored coordinates for every Thread with a line
    range and every reply with pieces, and they are not written back.
    """
    bind = op.get_bind()
    ranges = bind.execute(
        sa.select(sa.func.count())
        .select_from(sa.table("review_thread_placement"))
        .where(
            (sa.column("target_kind") == "range")
            & sa.column("outdated_reason").is_(None)
        )
    ).scalar_one()
    pieces = bind.execute(
        sa.select(sa.func.count()).select_from(sa.table("review_piece"))
    ).scalar_one()
    if ranges + pieces > 0:
        raise RuntimeError(
            f"{ranges} Thread placement(s) on a line range and {pieces} reply "
            "piece(s) exist; their stored coordinates were dropped and are "
            "not restored. Keep this revision."
        )
    with op.batch_alter_table("review_thread_placement") as batch:
        batch.add_column(
            sa.Column("private_locator", sa.LargeBinary(), nullable=True)
        )
    with op.batch_alter_table("review_piece") as batch:
        batch.add_column(
            sa.Column("private_locator", sa.LargeBinary(), nullable=True)
        )
        batch.create_check_constraint(
            "ck_review_piece_locator",
            sa.column("private_locator").is_(None)
            | (sa.column("position") == 0),
        )
