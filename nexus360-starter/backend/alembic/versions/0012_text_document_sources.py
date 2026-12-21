"""Add provenance for human-imported plain text; preserve confirmed notes."""
from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

SOURCE_CHECK = "(origin = 'document' AND source_filename IS NOT NULL AND length(source_filename) BETWEEN 1 AND 120 AND source_text_hash IS NOT NULL AND length(source_text_hash) = 64) OR (origin <> 'document' AND source_filename IS NULL AND source_text_hash IS NULL)"


def upgrade():
    # No foreign keys point to knowledge_notes; snapshots remain opaque history.
    with op.batch_alter_table('knowledge_notes') as batch:
        batch.add_column(sa.Column('source_filename', sa.String(120)))
        batch.add_column(sa.Column('source_text_hash', sa.String(64)))
        batch.drop_constraint('ck_note_origin', type_='check')
        batch.create_check_constraint('ck_note_origin', "origin IN ('user','mission','document')")
        batch.create_check_constraint('ck_note_document_source', SOURCE_CHECK)


def downgrade():
    raise RuntimeError('Downgrade would remove source provenance. Restore a verified backup instead.')
