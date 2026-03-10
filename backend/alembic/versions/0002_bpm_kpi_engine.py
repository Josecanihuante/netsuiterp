"""
Migration: Add BPM tables and extend BSC indicators/measurements
Revision ID: 0002_bpm_kpi_engine
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = '0002_bpm_kpi_engine'
down_revision = None   # Set this to the previous migration's revision if any
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Extend bsc_indicators with KPI Engine fields ─────────────────────────
    # Add new columns; existing rows get defaults
    op.add_column('bsc_indicators', sa.Column('formula', sa.Text(), nullable=True))
    op.add_column('bsc_indicators', sa.Column('frequency', sa.String(20), nullable=False,
                                               server_default='Mensual'))
    op.add_column('bsc_indicators', sa.Column('category', sa.String(50), nullable=True))
    op.add_column('bsc_indicators', sa.Column('alert_red', sa.Numeric(18, 4), nullable=True))
    op.add_column('bsc_indicators', sa.Column('alert_yellow', sa.Numeric(18, 4), nullable=True))
    op.add_column('bsc_indicators', sa.Column('alert_green', sa.Numeric(18, 4), nullable=True))
    op.add_column('bsc_indicators', sa.Column('alert_direction', sa.String(10), nullable=False,
                                               server_default='higher'))

    # ── Extend bsc_measurements with period and trend fields ─────────────────
    op.add_column('bsc_measurements', sa.Column('period', sa.String(20), nullable=True))
    op.add_column('bsc_measurements', sa.Column('previous_value', sa.Numeric(18, 4), nullable=True))
    op.add_column('bsc_measurements', sa.Column('variance_pct', sa.Numeric(10, 4), nullable=True))
    op.add_column('bsc_measurements', sa.Column('is_auto_calculated', sa.Boolean(), nullable=False,
                                                  server_default='false'))

    # Add index for period lookups
    op.create_index('ix_bsc_measurements_period', 'bsc_measurements', ['tenant_id', 'period'])

    # ── Create BPM Process Definitions table ─────────────────────────────────
    op.create_table(
        'bpm_process_definitions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column('key', sa.String(100), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('bpmn_xml', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_by', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id'), nullable=True),
        sa.Column('category', sa.String(50), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('tenant_id', 'key', 'version', name='uq_bpm_def_tenant_key_ver'),
    )
    op.create_index('ix_bpm_def_tenant', 'bpm_process_definitions', ['tenant_id'])

    # ── Create BPM Process Instances table ───────────────────────────────────
    op.create_table(
        'bpm_process_instances',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column('definition_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('bpm_process_definitions.id'), nullable=False),
        sa.Column('business_key', sa.String(100), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='running'),
        sa.Column('started_by', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id'), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('variables', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('current_state', postgresql.JSONB(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_bpm_inst_tenant_status', 'bpm_process_instances', ['tenant_id', 'status'])
    op.create_index('ix_bpm_inst_tenant_def', 'bpm_process_instances', ['tenant_id', 'definition_id'])

    # ── Create BPM Process Tasks table ───────────────────────────────────────
    op.create_table(
        'bpm_process_tasks',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column('instance_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('bpm_process_instances.id'), nullable=False),
        sa.Column('task_key', sa.String(100), nullable=False),
        sa.Column('task_name', sa.String(200), nullable=False),
        sa.Column('task_type', sa.String(20), nullable=False, server_default='user'),
        sa.Column('status', sa.String(20), nullable=False, server_default='pending'),
        sa.Column('assigned_to', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id'), nullable=True),
        sa.Column('due_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_by', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id'), nullable=True),
        sa.Column('form_data', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('comments', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_bpm_task_tenant_status', 'bpm_process_tasks', ['tenant_id', 'status'])
    op.create_index('ix_bpm_task_tenant_assigned', 'bpm_process_tasks', ['tenant_id', 'assigned_to'])
    op.create_index('ix_bpm_task_instance', 'bpm_process_tasks', ['instance_id'])


def downgrade() -> None:
    # Drop BPM tables
    op.drop_table('bpm_process_tasks')
    op.drop_table('bpm_process_instances')
    op.drop_table('bpm_process_definitions')

    # Remove extended BSC Measurement columns
    op.drop_index('ix_bsc_measurements_period')
    op.drop_column('bsc_measurements', 'is_auto_calculated')
    op.drop_column('bsc_measurements', 'variance_pct')
    op.drop_column('bsc_measurements', 'previous_value')
    op.drop_column('bsc_measurements', 'period')

    # Remove extended BSC Indicator columns
    op.drop_column('bsc_indicators', 'alert_direction')
    op.drop_column('bsc_indicators', 'alert_green')
    op.drop_column('bsc_indicators', 'alert_yellow')
    op.drop_column('bsc_indicators', 'alert_red')
    op.drop_column('bsc_indicators', 'category')
    op.drop_column('bsc_indicators', 'frequency')
    op.drop_column('bsc_indicators', 'formula')
