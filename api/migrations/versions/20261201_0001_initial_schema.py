"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-01 09:20:53.789456
"""

from __future__ import annotations

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


# audit_events is append-only: the hash chain is the proof, this trigger is the guard.
# TRUNCATE (make demo reset) is still allowed: it starts a new chain from the genesis hash.
AUDIT_GUARD = """
CREATE OR REPLACE FUNCTION audit_events_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_events is append-only (% blocked)', TG_OP;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER audit_events_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_events
    FOR EACH ROW EXECUTE FUNCTION audit_events_append_only();
"""


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('alerts',
    sa.Column('alert_id', sa.String(length=64), nullable=False),
    sa.Column('dataset', sa.String(length=64), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('metric', sa.String(length=64), nullable=False),
    sa.Column('campaign_id', sa.String(length=64), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('detected_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('state', sa.String(length=16), nullable=False),
    sa.Column('severity', sa.String(length=8), nullable=False),
    sa.Column('impact_irr', sa.BigInteger(), nullable=True),
    sa.Column('affected_events', sa.Integer(), nullable=False),
    sa.Column('signals', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('merged_alert_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.PrimaryKeyConstraint('alert_id', name=op.f('pk_alerts'))
    )
    op.create_index(op.f('ix_alerts_dataset'), 'alerts', ['dataset'], unique=False)
    op.create_index(op.f('ix_alerts_detected_at'), 'alerts', ['detected_at'], unique=False)
    op.create_index(op.f('ix_alerts_state'), 'alerts', ['state'], unique=False)
    op.create_table('audit_events',
    sa.Column('seq', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('actor', sa.String(length=128), nullable=False),
    sa.Column('action', sa.String(length=64), nullable=False),
    sa.Column('object_ref', sa.String(length=128), nullable=False),
    sa.Column('detail', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('tokens_in', sa.BigInteger(), nullable=False),
    sa.Column('tokens_out', sa.BigInteger(), nullable=False),
    sa.Column('cost_irr', sa.BigInteger(), nullable=False),
    sa.Column('prev_hash', sa.String(length=64), nullable=False),
    sa.Column('hash', sa.String(length=64), nullable=False),
    sa.PrimaryKeyConstraint('seq', name=op.f('pk_audit_events')),
    sa.UniqueConstraint('hash', name=op.f('uq_audit_events_hash'))
    )
    op.create_index(op.f('ix_audit_events_action'), 'audit_events', ['action'], unique=False)
    op.create_index(op.f('ix_audit_events_at'), 'audit_events', ['at'], unique=False)
    op.create_index(op.f('ix_audit_events_object_ref'), 'audit_events', ['object_ref'], unique=False)
    op.create_table('catalog_items',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('sku', sa.String(length=64), nullable=False),
    sa.Column('operator', sa.String(length=32), nullable=False),
    sa.Column('name_fa', sa.Text(), nullable=False),
    sa.Column('data_mb', sa.BigInteger(), nullable=True),
    sa.Column('days', sa.Integer(), nullable=False),
    sa.Column('price_irr', sa.BigInteger(), nullable=False),
    sa.Column('channel', sa.String(length=16), nullable=True),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('valid_from', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('valid_to', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_catalog_items'))
    )
    op.create_index(op.f('ix_catalog_items_sku_valid_from'), 'catalog_items', ['sku', 'valid_from'], unique=False)
    op.create_table('documents',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('uploaded_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_documents'))
    )
    op.create_index(op.f('ix_documents_sha256'), 'documents', ['sha256'], unique=False)
    op.create_table('domestic_services',
    sa.Column('service_id', sa.String(length=64), nullable=False),
    sa.Column('name_fa', sa.Text(), nullable=False),
    sa.Column('rate_ratio', sa.String(length=8), nullable=False),
    sa.Column('registered_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ip_ranges', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.PrimaryKeyConstraint('service_id', name=op.f('pk_domestic_services'))
    )
    op.create_table('events',
    sa.Column('dataset', sa.String(length=64), nullable=False),
    sa.Column('event_id', sa.String(length=64), nullable=False),
    sa.Column('kind', sa.String(length=24), nullable=False),
    sa.Column('subscriber_id', sa.String(length=64), nullable=False),
    sa.Column('sku', sa.String(length=64), nullable=True),
    sa.Column('service_id', sa.String(length=64), nullable=True),
    sa.Column('channel', sa.String(length=16), nullable=True),
    sa.Column('volume_mb', sa.BigInteger(), nullable=True),
    sa.Column('charged_irr', sa.BigInteger(), nullable=False),
    sa.Column('charged_mb', sa.BigInteger(), nullable=True),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ingested_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('payment_id', sa.String(length=64), nullable=True),
    sa.PrimaryKeyConstraint('dataset', 'event_id', name=op.f('pk_events'))
    )
    op.create_index(op.f('ix_events_dataset_ingested_at'), 'events', ['dataset', 'ingested_at'], unique=False)
    op.create_index(op.f('ix_events_dataset_occurred_at'), 'events', ['dataset', 'occurred_at'], unique=False)
    op.create_index(op.f('ix_events_dataset_sku'), 'events', ['dataset', 'sku'], unique=False)
    op.create_index(op.f('ix_events_payment_id'), 'events', ['payment_id'], unique=False)
    op.create_table('incidents',
    sa.Column('incident_id', sa.String(length=64), nullable=False),
    sa.Column('alert_id', sa.String(length=64), nullable=False),
    sa.Column('state', sa.String(length=24), nullable=False),
    sa.Column('hypotheses', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('steps', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('tool_calls_used', sa.Integer(), nullable=False),
    sa.Column('tool_calls_budget', sa.Integer(), nullable=False),
    sa.Column('confirmed_rank', sa.Integer(), nullable=True),
    sa.Column('confirmed_by', sa.String(length=128), nullable=True),
    sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('confirmed_cause', sa.Text(), nullable=True),
    sa.Column('cause_embedding', pgvector.sqlalchemy.vector.VECTOR(dim=1024), nullable=True),
    sa.Column('dropped_unsupported_claims', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('incident_id', name=op.f('pk_incidents'))
    )
    op.create_index(op.f('ix_incidents_alert_id'), 'incidents', ['alert_id'], unique=False)
    op.create_index(op.f('ix_incidents_state'), 'incidents', ['state'], unique=False)
    op.create_table('jobs',
    sa.Column('job_id', sa.String(length=64), nullable=False),
    sa.Column('type', sa.String(length=64), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('state', sa.String(length=8), nullable=False),
    sa.Column('progress_bp', sa.Integer(), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('max_attempts', sa.Integer(), nullable=False),
    sa.Column('worker', sa.String(length=64), nullable=True),
    sa.Column('result_ref', sa.Text(), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('run_after', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('heartbeat_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('job_id', name=op.f('pk_jobs'))
    )
    op.create_index(op.f('ix_jobs_state_run_after'), 'jobs', ['state', 'run_after'], unique=False)
    op.create_index(op.f('ix_jobs_type'), 'jobs', ['type'], unique=False)
    op.create_table('tariff_bands',
    sa.Column('band_id', sa.String(length=64), nullable=False),
    sa.Column('floor_per_gb_irr', sa.BigInteger(), nullable=False),
    sa.Column('ceiling_per_gb_irr', sa.BigInteger(), nullable=False),
    sa.Column('assumed', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('band_id', name=op.f('pk_tariff_bands'))
    )
    op.create_table('tests',
    sa.Column('test_id', sa.String(length=64), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('given', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('when', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('expect', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('origin', sa.String(length=16), nullable=False),
    sa.Column('origin_ref', sa.String(length=64), nullable=False),
    sa.Column('scope', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('approved_by', sa.String(length=128), nullable=True),
    sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('test_id', name=op.f('pk_tests'))
    )
    op.create_index(op.f('ix_tests_origin'), 'tests', ['origin'], unique=False)
    op.create_index(op.f('ix_tests_origin_ref'), 'tests', ['origin_ref'], unique=False)
    op.create_index(op.f('ix_tests_status'), 'tests', ['status'], unique=False)
    op.create_table('tickets',
    sa.Column('dataset', sa.String(length=64), nullable=False),
    sa.Column('ticket_id', sa.String(length=64), nullable=False),
    sa.Column('text_fa', sa.Text(), nullable=False),
    sa.Column('campaign_id', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=1024), nullable=True),
    sa.Column('embedding_model', sa.String(length=64), nullable=True),
    sa.PrimaryKeyConstraint('dataset', 'ticket_id', name=op.f('pk_tickets'))
    )
    op.create_index(op.f('ix_tickets_dataset_created_at'), 'tickets', ['dataset', 'created_at'], unique=False)
    op.create_table('clauses',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('document_id', sa.String(length=64), nullable=False),
    sa.Column('no', sa.String(length=32), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('start_offset', sa.Integer(), nullable=False),
    sa.Column('end_offset', sa.Integer(), nullable=False),
    sa.Column('ambiguous_terms', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_clauses_document_id_documents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_clauses')),
    sa.UniqueConstraint('document_id', 'no', name=op.f('uq_clauses_document_id_no'))
    )
    op.create_index(op.f('ix_clauses_document_id'), 'clauses', ['document_id'], unique=False)
    op.create_table('evidence',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('incident_id', sa.String(length=64), nullable=False),
    sa.Column('evidence_id', sa.String(length=32), nullable=False),
    sa.Column('tool', sa.String(length=64), nullable=False),
    sa.Column('summary', sa.Text(), nullable=False),
    sa.Column('rows', sa.Integer(), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['incident_id'], ['incidents.incident_id'], name=op.f('fk_evidence_incident_id_incidents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_evidence')),
    sa.UniqueConstraint('incident_id', 'evidence_id', name=op.f('uq_evidence_incident_id_evidence_id'))
    )
    op.create_index(op.f('ix_evidence_incident_id'), 'evidence', ['incident_id'], unique=False)
    op.create_table('rulesets',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('document_id', sa.String(length=64), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('locked', sa.Boolean(), nullable=False),
    sa.Column('locked_by', sa.String(length=128), nullable=True),
    sa.Column('locked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_rulesets_document_id_documents')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rulesets')),
    sa.UniqueConstraint('document_id', 'version', name=op.f('uq_rulesets_document_id_version'))
    )
    op.create_index(op.f('ix_rulesets_document_id'), 'rulesets', ['document_id'], unique=False)
    op.create_table('rehearsals',
    sa.Column('rehearsal_id', sa.String(length=64), nullable=False),
    sa.Column('ruleset_id', sa.String(length=64), nullable=False),
    sa.Column('sut_version', sa.String(length=8), nullable=False),
    sa.Column('readiness', sa.String(length=8), nullable=True),
    sa.Column('report', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['ruleset_id'], ['rulesets.id'], name=op.f('fk_rehearsals_ruleset_id_rulesets')),
    sa.PrimaryKeyConstraint('rehearsal_id', name=op.f('pk_rehearsals'))
    )
    op.create_index(op.f('ix_rehearsals_ruleset_id'), 'rehearsals', ['ruleset_id'], unique=False)
    op.create_table('rules',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('ruleset_id', sa.String(length=64), nullable=False),
    sa.Column('rule_id', sa.String(length=64), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('when', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('assert', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('severity', sa.String(length=8), nullable=False),
    sa.Column('source_document_id', sa.String(length=64), nullable=False),
    sa.Column('source_clause_no', sa.String(length=32), nullable=False),
    sa.Column('source_quote', sa.Text(), nullable=True),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('confidence_bp', sa.Integer(), nullable=True),
    sa.Column('proposed_by', sa.String(length=8), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['ruleset_id'], ['rulesets.id'], name=op.f('fk_rules_ruleset_id_rulesets'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rules')),
    sa.UniqueConstraint('ruleset_id', 'rule_id', name=op.f('uq_rules_ruleset_id_rule_id'))
    )
    op.create_index(op.f('ix_rules_rule_id'), 'rules', ['rule_id'], unique=False)
    op.create_index(op.f('ix_rules_ruleset_id'), 'rules', ['ruleset_id'], unique=False)
    op.create_index(op.f('ix_rules_status'), 'rules', ['status'], unique=False)
    op.create_table('test_runs',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('rehearsal_id', sa.String(length=64), nullable=True),
    sa.Column('test_id', sa.String(length=64), nullable=False),
    sa.Column('rule_id', sa.String(length=64), nullable=True),
    sa.Column('sut_version', sa.String(length=8), nullable=False),
    sa.Column('outcome', sa.String(length=8), nullable=False),
    sa.Column('expected', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('actual', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('delta_irr', sa.BigInteger(), nullable=True),
    sa.Column('source', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('trace_id', sa.String(length=64), nullable=True),
    sa.Column('trace', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('run_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['rehearsal_id'], ['rehearsals.rehearsal_id'], name=op.f('fk_test_runs_rehearsal_id_rehearsals'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_test_runs'))
    )
    op.create_index(op.f('ix_test_runs_outcome'), 'test_runs', ['outcome'], unique=False)
    op.create_index(op.f('ix_test_runs_rehearsal_id'), 'test_runs', ['rehearsal_id'], unique=False)
    op.create_index(op.f('ix_test_runs_test_id'), 'test_runs', ['test_id'], unique=False)
    op.execute(AUDIT_GUARD)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_events_no_update_delete ON audit_events")
    op.execute("DROP FUNCTION IF EXISTS audit_events_append_only()")
    op.drop_index(op.f('ix_test_runs_test_id'), table_name='test_runs')
    op.drop_index(op.f('ix_test_runs_rehearsal_id'), table_name='test_runs')
    op.drop_index(op.f('ix_test_runs_outcome'), table_name='test_runs')
    op.drop_table('test_runs')
    op.drop_index(op.f('ix_rules_status'), table_name='rules')
    op.drop_index(op.f('ix_rules_ruleset_id'), table_name='rules')
    op.drop_index(op.f('ix_rules_rule_id'), table_name='rules')
    op.drop_table('rules')
    op.drop_index(op.f('ix_rehearsals_ruleset_id'), table_name='rehearsals')
    op.drop_table('rehearsals')
    op.drop_index(op.f('ix_rulesets_document_id'), table_name='rulesets')
    op.drop_table('rulesets')
    op.drop_index(op.f('ix_evidence_incident_id'), table_name='evidence')
    op.drop_table('evidence')
    op.drop_index(op.f('ix_clauses_document_id'), table_name='clauses')
    op.drop_table('clauses')
    op.drop_index(op.f('ix_tickets_dataset_created_at'), table_name='tickets')
    op.drop_table('tickets')
    op.drop_index(op.f('ix_tests_status'), table_name='tests')
    op.drop_index(op.f('ix_tests_origin_ref'), table_name='tests')
    op.drop_index(op.f('ix_tests_origin'), table_name='tests')
    op.drop_table('tests')
    op.drop_table('tariff_bands')
    op.drop_index(op.f('ix_jobs_type'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_state_run_after'), table_name='jobs')
    op.drop_table('jobs')
    op.drop_index(op.f('ix_incidents_state'), table_name='incidents')
    op.drop_index(op.f('ix_incidents_alert_id'), table_name='incidents')
    op.drop_table('incidents')
    op.drop_index(op.f('ix_events_payment_id'), table_name='events')
    op.drop_index(op.f('ix_events_dataset_sku'), table_name='events')
    op.drop_index(op.f('ix_events_dataset_occurred_at'), table_name='events')
    op.drop_index(op.f('ix_events_dataset_ingested_at'), table_name='events')
    op.drop_table('events')
    op.drop_table('domestic_services')
    op.drop_index(op.f('ix_documents_sha256'), table_name='documents')
    op.drop_table('documents')
    op.drop_index(op.f('ix_catalog_items_sku_valid_from'), table_name='catalog_items')
    op.drop_table('catalog_items')
    op.drop_index(op.f('ix_audit_events_object_ref'), table_name='audit_events')
    op.drop_index(op.f('ix_audit_events_at'), table_name='audit_events')
    op.drop_index(op.f('ix_audit_events_action'), table_name='audit_events')
    op.drop_table('audit_events')
    op.drop_index(op.f('ix_alerts_state'), table_name='alerts')
    op.drop_index(op.f('ix_alerts_detected_at'), table_name='alerts')
    op.drop_index(op.f('ix_alerts_dataset'), table_name='alerts')
    op.drop_table('alerts')
