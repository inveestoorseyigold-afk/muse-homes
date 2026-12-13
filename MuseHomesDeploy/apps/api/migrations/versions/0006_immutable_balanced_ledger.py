"""Enforce append-only audit records and balanced posted ledger batches in PostgreSQL.

Revision ID: 0006_immutable_balanced_ledger
Revises: 0005_lease_dispute_maintenance
"""
from alembic import op

revision = "0006_immutable_balanced_ledger"
down_revision = "0005_lease_dispute_maintenance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        CREATE FUNCTION muse_assert_balanced_ledger_batch(batch_uuid uuid)
        RETURNS void AS $$
        DECLARE
            batch_status text;
            debit_total bigint;
            credit_total bigint;
        BEGIN
            SELECT status INTO batch_status FROM ledger_batches WHERE id = batch_uuid;
            IF batch_status = 'POSTED' THEN
                SELECT
                    COALESCE(SUM(CASE WHEN direction = 'DEBIT' THEN amount_kobo ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN direction = 'CREDIT' THEN amount_kobo ELSE 0 END), 0)
                INTO debit_total, credit_total
                FROM financial_ledger_entries WHERE batch_id = batch_uuid;
                IF debit_total <= 0 OR debit_total <> credit_total THEN
                    RAISE EXCEPTION 'Ledger batch % is not balanced', batch_uuid;
                END IF;
            END IF;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE FUNCTION muse_check_ledger_entry_balance()
        RETURNS trigger AS $$
        BEGIN
            PERFORM muse_assert_balanced_ledger_batch(COALESCE(NEW.batch_id, OLD.batch_id));
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE FUNCTION muse_check_ledger_batch_balance()
        RETURNS trigger AS $$
        BEGIN
            PERFORM muse_assert_balanced_ledger_batch(NEW.id);
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER financial_ledger_entries_balanced
        AFTER INSERT OR UPDATE OR DELETE ON financial_ledger_entries
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
        EXECUTE FUNCTION muse_check_ledger_entry_balance();
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER ledger_batches_balanced
        AFTER INSERT OR UPDATE ON ledger_batches
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
        EXECUTE FUNCTION muse_check_ledger_batch_balance();
    """)
    op.execute("""
        CREATE FUNCTION muse_reject_immutable_record_change()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'This record is append-only';
        END;
        $$ LANGUAGE plpgsql;
    """)
    for table in ("financial_ledger_entries", "audit_events", "listing_reviews"):
        op.execute(f"""
            CREATE TRIGGER {table}_append_only
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION muse_reject_immutable_record_change();
        """)
    op.execute("""
        CREATE FUNCTION muse_reject_posted_ledger_batch_change()
        RETURNS trigger AS $$
        BEGIN
            IF OLD.status = 'POSTED' THEN
                RAISE EXCEPTION 'Posted ledger batches cannot be changed or deleted';
            END IF;
            RETURN COALESCE(NEW, OLD);
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER ledger_batches_posted_immutable
        BEFORE UPDATE OR DELETE ON ledger_batches
        FOR EACH ROW EXECUTE FUNCTION muse_reject_posted_ledger_batch_change();
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in ("financial_ledger_entries", "audit_events", "listing_reviews"):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_append_only ON {table}")
    op.execute("DROP TRIGGER IF EXISTS financial_ledger_entries_balanced ON financial_ledger_entries")
    op.execute("DROP TRIGGER IF EXISTS ledger_batches_balanced ON ledger_batches")
    op.execute("DROP TRIGGER IF EXISTS ledger_batches_posted_immutable ON ledger_batches")
    op.execute("DROP FUNCTION IF EXISTS muse_reject_posted_ledger_batch_change()")
    op.execute("DROP FUNCTION IF EXISTS muse_reject_immutable_record_change()")
    op.execute("DROP FUNCTION IF EXISTS muse_check_ledger_batch_balance()")
    op.execute("DROP FUNCTION IF EXISTS muse_check_ledger_entry_balance()")
    op.execute("DROP FUNCTION IF EXISTS muse_assert_balanced_ledger_batch(uuid)")

