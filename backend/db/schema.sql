-- FindBack Canonical PostgreSQL + pgvector Schema
-- Compatible with PostgreSQL 15+ and pgvector >= 0.5.0

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    email           TEXT UNIQUE NOT NULL,
    phone_private   TEXT, -- Strictly internal; never returned to other users
    role            TEXT NOT NULL CHECK (role IN ('owner', 'finder', 'staff')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS items (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_type         TEXT NOT NULL CHECK (report_type IN ('lost', 'found')),
    reporter_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status              TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'matched', 'returned', 'closed')),
    description         TEXT NOT NULL,
    category            TEXT NOT NULL DEFAULT 'other',
    colour              TEXT DEFAULT '',
    brand               TEXT DEFAULT '',
    distinguishing_marks JSONB NOT NULL DEFAULT '[]'::jsonb,
    hidden_details      JSONB NOT NULL DEFAULT '{}'::jsonb, -- Never exposed pre-verification
    ai_extracted        JSONB NOT NULL DEFAULT '{}'::jsonb,
    user_corrected      BOOLEAN NOT NULL DEFAULT FALSE,
    intake_questions    JSONB NOT NULL DEFAULT '[]'::jsonb,
    photo_path          TEXT,
    redacted_photo_path TEXT,
    pii_redacted        BOOLEAN NOT NULL DEFAULT FALSE,
    is_high_value       BOOLEAN NOT NULL DEFAULT FALSE,
    contains_id         BOOLEAN NOT NULL DEFAULT FALSE,
    time_start          TIMESTAMPTZ NOT NULL,
    time_end            TIMESTAMPTZ NOT NULL,
    location_name       TEXT NOT NULL,
    latitude            DOUBLE PRECISION NOT NULL,
    longitude           DOUBLE PRECISION NOT NULL,
    clip_embedding      vector(512),
    text_embedding      vector(384),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_items_type_status ON items (report_type, status);
CREATE INDEX IF NOT EXISTS idx_items_clip_hnsw ON items USING hnsw (clip_embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_items_text_hnsw ON items USING hnsw (text_embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS cases (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lost_item_id            UUID REFERENCES items(id) ON DELETE SET NULL,
    found_item_id           UUID REFERENCES items(id) ON DELETE SET NULL,
    owner_id                UUID REFERENCES users(id) ON DELETE SET NULL,
    finder_id               UUID REFERENCES users(id) ON DELETE SET NULL,
    state                   TEXT NOT NULL CHECK (
        state IN (
            'Open',
            'Possible match',
            'Verifying',
            'Approved',
            'Pickup scheduled',
            'Returned',
            'Rejected',
            'Escalated'
        )
    ),
    match_score             DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    image_similarity        DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    text_similarity         DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    time_plausibility       DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    distance_meters         DOUBLE PRECISION,
    match_reasons           JSONB NOT NULL DEFAULT '[]'::jsonb,
    requires_staff_approval BOOLEAN NOT NULL DEFAULT FALSE,
    staff_reviewer_id       UUID REFERENCES users(id) ON DELETE SET NULL,
    staff_decision_note     TEXT,
    attempt_count           INTEGER NOT NULL DEFAULT 0,
    max_attempts            INTEGER NOT NULL DEFAULT 3,
    workflow_trace          JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    returned_at             TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_cases_state ON cases (state);
CREATE INDEX IF NOT EXISTS idx_cases_owner ON cases (owner_id);

CREATE TABLE IF NOT EXISTS verification_sessions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id         UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    attempt_number  INTEGER NOT NULL,
    questions       JSONB NOT NULL DEFAULT '[]'::jsonb,
    answers         JSONB NOT NULL DEFAULT '[]'::jsonb,
    evaluation      JSONB NOT NULL DEFAULT '{}'::jsonb,
    score           DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    passed          BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS notifications (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    case_id     UUID REFERENCES cases(id) ON DELETE CASCADE,
    channel     TEXT NOT NULL CHECK (channel IN ('in_app', 'email')),
    title       TEXT NOT NULL,
    body        TEXT NOT NULL,
    is_read     BOOLEAN NOT NULL DEFAULT FALSE,
    metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS email_outbox (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    recipient_email TEXT NOT NULL,
    case_id         UUID REFERENCES cases(id) ON DELETE CASCADE,
    subject         TEXT NOT NULL,
    body            TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'sent',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS handovers (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id             UUID NOT NULL UNIQUE REFERENCES cases(id) ON DELETE CASCADE,
    pickup_location     TEXT NOT NULL,
    pickup_window_start TIMESTAMPTZ NOT NULL,
    pickup_window_end   TIMESTAMPTZ NOT NULL,
    qr_token            TEXT NOT NULL UNIQUE,
    qr_svg              TEXT NOT NULL,
    otp_code_hash       TEXT NOT NULL,
    otp_preview         TEXT NOT NULL, -- Only serialized to verified owner
    used                BOOLEAN NOT NULL DEFAULT FALSE,
    confirmed_by_staff_id UUID REFERENCES users(id) ON DELETE SET NULL,
    confirmed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id     UUID REFERENCES cases(id) ON DELETE CASCADE,
    actor_id    UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_role  TEXT NOT NULL,
    action      TEXT NOT NULL,
    details     JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_case ON audit_logs (case_id, created_at);
