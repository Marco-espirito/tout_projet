"""Initial collection schema. Frozen migration, independent of future models."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False, unique=True),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("rss_url", sa.Text()),
        sa.Column("country", sa.String(2)),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("source_type", sa.String(20), nullable=False),
        sa.Column("reliability_score", sa.Integer()),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("reliability_score BETWEEN 0 AND 100"),
        sa.CheckConstraint("source_type IN ('rss','api','scraper','official')"),
    )
    op.create_table(
        "articles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "source_id", sa.Integer(), sa.ForeignKey("sources.id"), nullable=False
        ),
        sa.Column("external_id", sa.Text()),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("raw_content", sa.Text()),
        sa.Column("cleaned_content", sa.Text(), nullable=False),
        sa.Column("author", sa.Text()),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("image_url", sa.Text()),
        sa.Column("hash", sa.String(64), nullable=False, unique=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.UniqueConstraint("source_id", "url", name="uq_articles_source_url"),
    )
    for column in ("source_id", "published_at", "collected_at"):
        op.create_index(f"ix_articles_{column}", "articles", [column])
    op.create_table(
        "news_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("category", sa.String(30)),
        sa.Column("region", sa.String(50)),
        sa.Column("country", sa.String(2)),
        sa.Column("importance_score", sa.Integer()),
        sa.Column("urgency_score", sa.Integer()),
        sa.Column("confidence_score", sa.Integer()),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("importance_score BETWEEN 0 AND 100"),
        sa.CheckConstraint("urgency_score BETWEEN 0 AND 100"),
        sa.CheckConstraint("confidence_score BETWEEN 0 AND 100"),
        sa.CheckConstraint(
            "status IN ('detected','analyzing','verified','uncertain','rejected',"
            "'video_ready','published')"
        ),
    )
    for column in ("status", "first_seen_at"):
        op.create_index(f"ix_news_events_{column}", "news_events", [column])
    op.create_table(
        "event_articles",
        sa.Column(
            "event_id",
            sa.Integer(),
            sa.ForeignKey("news_events.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "article_id",
            sa.Integer(),
            sa.ForeignKey("articles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("similarity_score", sa.Float()),
    )
    op.create_index("ix_event_articles_article_id", "event_articles", ["article_id"])


def downgrade() -> None:
    for table in ("event_articles", "news_events", "articles", "sources"):
        op.drop_table(table)
