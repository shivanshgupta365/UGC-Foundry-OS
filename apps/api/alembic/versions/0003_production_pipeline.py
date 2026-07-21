"""Add production automation, media, publishing, and learning records."""

import sqlalchemy as sa
from alembic import op

from ugc_foundry import models  # noqa: F401
from ugc_foundry.database import Base

revision = "0003_production_pipeline"
down_revision = "0002_pipeline_studio"
branch_labels = None
depends_on = None


ASSET_COLUMNS: dict[str, sa.Column] = {
    "model_revision": sa.Column("model_revision", sa.String(length=240), nullable=True),
    "generation_seed": sa.Column("generation_seed", sa.Integer(), nullable=True),
    "generation_settings": sa.Column("generation_settings", sa.JSON(), nullable=False, server_default="{}"),
    "rights_status": sa.Column(
        "rights_status", sa.String(length=40), nullable=False, server_default="REVIEW_REQUIRED"
    ),
    "rights_reference": sa.Column("rights_reference", sa.String(length=1000), nullable=True),
    "synthetic": sa.Column("synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
    "parent_asset_id": sa.Column(
        "parent_asset_id", sa.Uuid(), sa.ForeignKey("assets.id"), nullable=True
    ),
    "metadata_json": sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
}


NEW_TABLES = [
    "automation_recipes",
    "automation_recipe_runs",
    "pipeline_stage_runs",
    "durable_jobs",
    "job_attempts",
    "stage_artifacts",
    "approval_requests",
    "narration_tracks",
    "caption_tracks",
    "audio_mixes",
    "social_accounts",
    "oauth_sessions",
    "publications",
    "public_media_grants",
    "publish_receipts",
    "generation_snapshots",
    "analytics_snapshots",
    "experiment_variants",
    "product_intakes",
    "talent_consents",
    "model_manifests",
]


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    asset_columns = {column["name"] for column in inspector.get_columns("assets")}
    missing = [column for name, column in ASSET_COLUMNS.items() if name not in asset_columns]
    if missing:
        with op.batch_alter_table("assets") as batch:
            for column in missing:
                batch.add_column(column)

    # The initial migration intentionally follows live metadata. Reuse that
    # convention so fresh installs and upgrades create the same table shapes.
    Base.metadata.create_all(bind=bind)
    refreshed = sa.inspect(bind)
    if "ix_assets_rights_status" not in {
        index["name"] for index in refreshed.get_indexes("assets")
    }:
        op.create_index("ix_assets_rights_status", "assets", ["rights_status"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    for table in reversed(NEW_TABLES):
        if table in tables:
            op.drop_table(table)
    asset_columns = {column["name"] for column in sa.inspect(bind).get_columns("assets")}
    with op.batch_alter_table("assets") as batch:
        for name in reversed(list(ASSET_COLUMNS)):
            if name in asset_columns:
                batch.drop_column(name)
