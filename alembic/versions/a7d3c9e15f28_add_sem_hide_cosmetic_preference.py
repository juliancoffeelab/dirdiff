"""Store sem's Hide cosmetic changes option.

Existing Profiles keep cosmetic changes visible. Upgrade adds a required field;
downgrade removes only this option.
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

revision: str = "a7d3c9e15f28"
down_revision: str | Sequence[str] | None = "3c7e5a9d1f62"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Preserve existing behavior and require explicit values for future writes."""
    with op.batch_alter_table("user_preferences") as batch:
        batch.add_column(
            sa.Column(
                "sem_hide_cosmetic",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
    with op.batch_alter_table("user_preferences") as batch:
        batch.alter_column("sem_hide_cosmetic", server_default=None)


def downgrade() -> None:
    """Remove the sem option, retaining other preferences."""
    with op.batch_alter_table("user_preferences") as batch:
        batch.drop_column("sem_hide_cosmetic")
