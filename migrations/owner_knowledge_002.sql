CREATE TABLE IF NOT EXISTS company_topic_markers (
    conversation BYTEA PRIMARY KEY CHECK (octet_length(conversation) = 32),
    marker BYTEA CHECK (marker IS NULL OR octet_length(marker) = 32),
    entity TEXT NOT NULL CHECK (entity IN ('oes', 'otis execution systems', 'chaseingreen',
        'lottovate', 'sportfolio', 'drinks with friendz')),
    expires_at TIMESTAMPTZ NOT NULL
);
