"""questions en attente

La question que Jarvis a posée sur un souvenir (« Tu as quitté Orange ? ») et la confirmation
qu'il attend avant de tout oublier : gardées avec la conversation, elles survivent à un
redémarrage du moteur.

Révision : 0013
Précédente : 0012
Créée le : 2026-11-11 16:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("attente_souvenir", sa.Integer(), nullable=True))
    op.add_column("conversations", sa.Column("attente_question", sa.Text(), nullable=True))
    op.add_column(
        "conversations",
        sa.Column("oubli_attendu", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    # SQLite sait retirer une colonne sans recréer la table.
    op.execute("ALTER TABLE conversations DROP COLUMN oubli_attendu")
    op.execute("ALTER TABLE conversations DROP COLUMN attente_question")
    op.execute("ALTER TABLE conversations DROP COLUMN attente_souvenir")
