"""Install owner knowledge into an explicitly named PostgreSQL database and schema.

The migration connection must own the pre-created dedicated schema. No startup DDL.
"""
import os
from pathlib import Path

from knowledge_store import KnowledgeStore
from persistent_analytics.database import AnalyticsTarget
from public_knowledge import SEED, validate


def migrate(store):
    from psycopg.types.json import Jsonb

    sql_files = sorted(Path(__file__).with_name('migrations').glob('owner_knowledge_*.sql'))
    with store.connect() as connection:
        store.target.verify(connection)
        connection.execute("SELECT pg_advisory_xact_lock(hashtext('oes_owner_knowledge_migration'))")
        for sql in sql_files:
            connection.execute(sql.read_text(encoding='utf-8-sig'))
        for key, record in SEED.items():
            connection.execute(
                'INSERT INTO knowledge_revisions(fact_id, record, approved_by, effective_at) '
                "SELECT %s,%s,'OES source-controlled baseline', %s "
                'WHERE NOT EXISTS (SELECT 1 FROM knowledge_revisions WHERE fact_id=%s)',
                (key, Jsonb(validate(key, record)), '2026-11-29T00:00:00Z', key))


if __name__ == '__main__':
    target = AnalyticsTarget(os.environ['OES_KNOWLEDGE_DATABASE'], os.environ['OES_KNOWLEDGE_SCHEMA'])
    if not target.expected_database or not target.schema:
        raise SystemExit('Both approved database and dedicated schema are required.')
    try:
        migrate(KnowledgeStore(os.environ['OES_KNOWLEDGE_MIGRATION_DSN'], target))
    except Exception:
        raise SystemExit('Knowledge migration failed. Verify the approved target and migration role.') from None
    print('Owner knowledge migration applied.')
