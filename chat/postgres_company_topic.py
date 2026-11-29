"""Multi-worker one-use topic markers in a narrowly scoped PostgreSQL table."""
from datetime import timedelta
from hashlib import sha256
import logging
import secrets

from .company_topic import COMPANY_ENTITIES, CONVERSATION_ID, TOPIC_TOKEN, CompanyTopicStore, TopicRecord
from knowledge_store import KnowledgeStore


LOG = logging.getLogger(__name__)


def digest(value):
    return sha256(value.encode('ascii')).digest()


class PostgresCompanyTopicStore(CompanyTopicStore):
    def __init__(self, dsn, target):
        self.store = KnowledgeStore(dsn, target)

    def has_active(self, conversation):
        if not isinstance(conversation, str) or not CONVERSATION_ID.fullmatch(conversation):
            return False
        try:
            with self.store.connect(read_only=True) as connection:
                self.store.target.verify(connection)
                return connection.execute(
                    'SELECT 1 FROM company_topic_markers WHERE conversation=%s AND expires_at>now()',
                    (digest(conversation),)).fetchone() is not None
        except Exception:
            LOG.warning('shared company topic lookup unavailable')
            return True

    def issue(self, conversation, entity, previous=None):
        if (not isinstance(conversation, str) or not CONVERSATION_ID.fullmatch(conversation)
                or entity not in COMPANY_ENTITIES):
            return None
        token = secrets.token_hex(32)
        key = digest(conversation)
        try:
            with self.store.connect() as connection:
                self.store.target.verify(connection)
                connection.execute("SELECT pg_advisory_xact_lock(hashtext('oes_company_topics_v1'))")
                connection.execute('DELETE FROM company_topic_markers WHERE expires_at<=now()')
                now, = connection.execute('SELECT now()').fetchone()
                expiry = (previous.expires if previous and previous.entity == entity
                          else now + timedelta(seconds=self.TTL_SECONDS))
                if expiry <= now:
                    return None
                saved = connection.execute(
                    'INSERT INTO company_topic_markers(conversation, marker, entity, expires_at) '
                    'SELECT %s,%s,%s,%s WHERE EXISTS '
                    '(SELECT 1 FROM company_topic_markers WHERE conversation=%s) '
                    'OR (SELECT count(*) FROM company_topic_markers)<%s '
                    'ON CONFLICT (conversation) DO UPDATE SET marker=EXCLUDED.marker, '
                    'entity=EXCLUDED.entity, expires_at=EXCLUDED.expires_at RETURNING conversation',
                    (key, digest(token), entity, expiry, key, self.MAX_RECORDS)).fetchone()
            return token if saved else None
        except Exception:
            LOG.warning('shared company topic update unavailable')
            return None

    def consume(self, conversation, token):
        if (not isinstance(conversation, str) or not CONVERSATION_ID.fullmatch(conversation)
                or not isinstance(token, str) or not TOPIC_TOKEN.fullmatch(token)):
            return None
        try:
            with self.store.connect() as connection:
                self.store.target.verify(connection)
                row = connection.execute(
                    'UPDATE company_topic_markers SET marker=NULL '
                    'WHERE conversation=%s AND marker=%s AND expires_at>now() RETURNING entity, expires_at',
                    (digest(conversation), digest(token))).fetchone()
            return TopicRecord(*row) if row else None
        except Exception:
            LOG.warning('shared company topic consume unavailable')
            return None

    def clear(self, conversation, previous):
        try:
            with self.store.connect() as connection:
                self.store.target.verify(connection)
                connection.execute(
                    'DELETE FROM company_topic_markers WHERE conversation=%s AND marker IS NULL '
                    'AND entity=%s AND expires_at=%s',
                    (digest(conversation), previous.entity, previous.expires))
        except Exception:
            LOG.warning('shared company topic exit unavailable')
