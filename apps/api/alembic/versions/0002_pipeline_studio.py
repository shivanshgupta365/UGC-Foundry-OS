"""Add durable automation-studio and local-generation jobs."""

import sqlalchemy as sa
from alembic import op

revision = "0002_pipeline_studio"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _record_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    # The historical 0001 migration uses live metadata. Fresh databases can
    # therefore already contain these tables, while databases stamped at 0001
    # still need them. Guard both paths so clean install and upgrade are safe.
    existing_tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "pipeline_runs" not in existing_tables:
        op.create_table(
            "pipeline_runs",
            *_record_columns(),
            sa.Column("project_id", sa.Uuid(), sa.ForeignKey("content_projects.id"), nullable=False),
            sa.Column("run_type", sa.String(length=40), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False),
            sa.Column("current_stage", sa.String(length=80), nullable=True),
            sa.Column("progress", sa.Float(), nullable=False),
            sa.Column("operator_input", sa.Text(), nullable=False),
            sa.Column("use_codex", sa.Boolean(), nullable=False),
            sa.Column("quality_target", sa.String(length=40), nullable=False),
            sa.Column("render_quality", sa.String(length=20), nullable=False),
            sa.Column("improvement_stages", sa.JSON(), nullable=False),
            sa.Column("stages", sa.JSON(), nullable=False),
            sa.Column("outputs", sa.JSON(), nullable=False),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("cancel_requested", sa.Boolean(), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_pipeline_runs_project_id", "pipeline_runs", ["project_id"])
        op.create_index("ix_pipeline_runs_status", "pipeline_runs", ["status"])
    if "local_generation_jobs" not in existing_tables:
        op.create_table(
            "local_generation_jobs",
            *_record_columns(),
            sa.Column("prompt_id", sa.String(length=180), nullable=False),
            sa.Column("capability", sa.String(length=40), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False),
            sa.Column("provider", sa.String(length=100), nullable=False),
            sa.Column("model", sa.String(length=180), nullable=False),
            sa.Column("prompt", sa.Text(), nullable=False),
            sa.Column("parameters", sa.JSON(), nullable=False),
            sa.Column("asset_id", sa.Uuid(), sa.ForeignKey("assets.id"), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("prompt_id"),
        )
        op.create_index("ix_local_generation_jobs_prompt_id", "local_generation_jobs", ["prompt_id"], unique=True)
        op.create_index("ix_local_generation_jobs_status", "local_generation_jobs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_local_generation_jobs_status", table_name="local_generation_jobs")
    op.drop_index("ix_local_generation_jobs_prompt_id", table_name="local_generation_jobs")
    op.drop_table("local_generation_jobs")
    op.drop_index("ix_pipeline_runs_status", table_name="pipeline_runs")
    op.drop_index("ix_pipeline_runs_project_id", table_name="pipeline_runs")
    op.drop_table("pipeline_runs")
