"""PostgreSQL storage for public revisions and owner-only drafts."""
from hashlib import sha256

from public_knowledge import validate


class KnowledgeStore:
    def __init__(self, dsn, target):
        self.dsn, self.target = dsn, target

    def connect(self, *, read_only=False):
        import psycopg
        options = ['statement_timeout=750' if read_only else 'statement_timeout=2000']
        if read_only:
            options.append('default_transaction_read_only=on')
        return psycopg.connect(self.dsn, connect_timeout=2, options=self.target.options(*options))

    def snapshot(self):
        with self.connect(read_only=True) as connection:
            self.target.verify(connection)
            elevated = connection.execute(
                "SELECT has_table_privilege('knowledge_drafts', 'SELECT') OR "
                "has_table_privilege('knowledge_revisions', 'SELECT') OR "
                "has_table_privilege('analytics_owner_sessions', 'SELECT') OR "
                "has_table_privilege('company_topic_markers', 'SELECT') OR "
                "has_table_privilege('analytics_owner_auth_state', 'SELECT') OR "
                "has_table_privilege('analytics_owner_login_attempts', 'SELECT')"
            ).fetchone()[0]
            if elevated:
                raise RuntimeError('Public knowledge role has private table privileges')
            rows = connection.execute(
                'SELECT fact_id, revision, record FROM effective_public_knowledge ORDER BY fact_id'
            ).fetchall()
        records = {key: validate(key, record) for key, _, record in rows}
        active = ','.join(str(revision) for _, revision, _ in rows)
        return sha256(active.encode()).hexdigest()[:16], records

    def owner_rows(self):
        with self.connect() as connection:
            self.target.verify(connection)
            drafts = connection.execute(
                'SELECT fact_id, version, record FROM knowledge_drafts ORDER BY fact_id LIMIT 100'
            ).fetchall()
            revisions = connection.execute(
                'SELECT fact_id, revision, record, effective_at, expires_at, approved_by, '
                'recorded_at FROM knowledge_revisions ORDER BY revision DESC LIMIT 100'
            ).fetchall()
            return drafts, revisions

    def change(self, action, fact_id, owner, *, record=None, version=None,
               effective_at=None, expires_at=None):
        from psycopg.types.json import Jsonb
        with self.connect() as connection:
            self.target.verify(connection)
            if action == 'draft':
                connection.execute(
                    'INSERT INTO knowledge_drafts(fact_id, record) VALUES (%s,%s) '
                    'ON CONFLICT (fact_id) DO UPDATE SET record=EXCLUDED.record, '
                    'version=DEFAULT',
                    (fact_id, Jsonb(validate(fact_id, record))))
            elif action == 'restore':
                previous = connection.execute(
                    'SELECT record FROM knowledge_revisions WHERE fact_id=%s AND revision=%s',
                    (fact_id, version)).fetchone()
                if not previous or previous[0] is None:
                    raise ValueError('Approved revision not found')
                self._restore_draft(connection, fact_id, previous[0])
            elif action in ('publish', 'withdraw'):
                # Serialize same-fact publications and withdrawals.
                connection.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (fact_id,))
                publication = None
                if action == 'publish':
                    row = connection.execute(
                        'SELECT record FROM knowledge_drafts WHERE fact_id=%s AND version=%s FOR UPDATE',
                        (fact_id, version)).fetchone()
                    if not row:
                        raise ValueError('Draft changed. Reload and review the current draft.')
                    publication = Jsonb(validate(fact_id, row[0]))
                connection.execute(
                    'INSERT INTO knowledge_revisions(fact_id, record, approved_by, effective_at, expires_at) '
                    'VALUES (%s,%s,%s,COALESCE(%s, now()),%s)',
                    (fact_id, publication, owner, effective_at, expires_at))
                if action == 'publish':
                    connection.execute('DELETE FROM knowledge_drafts WHERE fact_id=%s', (fact_id,))
            else:
                raise ValueError('Invalid action')

    @staticmethod
    def _restore_draft(connection, fact_id, record):
        from psycopg.types.json import Jsonb
        connection.execute(
            'INSERT INTO knowledge_drafts(fact_id, record) VALUES (%s,%s) '
            'ON CONFLICT (fact_id) DO UPDATE SET record=EXCLUDED.record, '
            'version=DEFAULT',
            (fact_id, Jsonb(validate(fact_id, record))))
