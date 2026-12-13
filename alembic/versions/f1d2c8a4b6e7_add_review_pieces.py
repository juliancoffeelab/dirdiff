"""Add the pieces an agent's reply points at.

A piece is a line range in one captured File side of the Snapshot the reply
was made on, with an optional note. The first piece of a reply also keeps the
private region coordinates a Thread origin keeps, so a later Snapshot can
place the Thread's marker from it. No existing row is rewritten.

Revision ID: f1d2c8a4b6e7
Revises: e5c1a7b3d920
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

revision: str = "f1d2c8a4b6e7"
down_revision: str | Sequence[str] | None = "e5c1a7b3d920"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `review_piece`."""
    op.create_table(
        "review_piece",
        sa.Column("operation_id", sa.String(length=32), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("snapshot_file_id", sa.String(length=32), nullable=False),
        sa.Column("side", sa.String(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("private_locator", sa.LargeBinary(), nullable=True),
        sa.CheckConstraint(
            "position >= 0 AND start_line >= 1 AND end_line >= start_line",
            name="ck_review_piece_lines",
        ),
        sa.CheckConstraint(
            "note IS NULL OR length(note) > 0", name="ck_review_piece_note"
        ),
        sa.CheckConstraint(
            "private_locator IS NULL OR position = 0",
            name="ck_review_piece_locator",
        ),
        sa.ForeignKeyConstraint(
            ["operation_id"],
            ["review_action.operation_id"],
            name="fk_review_piece_action",
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_file_id"],
            ["snapshot_file.id"],
            name="fk_review_piece_snapshot_file",
        ),
        sa.PrimaryKeyConstraint("operation_id", "position"),
    )


def downgrade() -> None:
    """Drop `review_piece`, refusing while any piece exists.

    The marker of a Thread whose reply has pieces was placed from them in
    every later Snapshot; without them those placements have no source.
    """
    pieces = (
        op.get_bind()
        .execute(
            sa.select(sa.func.count()).select_from(sa.table("review_piece"))
        )
        .scalar_one()
    )
    if pieces:
        raise RuntimeError(
            f"{pieces} reply piece(s) exist; dropping them loses what Thread "
            "markers were placed from. Keep this revision."
        )
    op.drop_table("review_piece")
