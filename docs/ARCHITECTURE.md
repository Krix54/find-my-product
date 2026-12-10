# FindBack — System Architecture & Database Schema

## 1. High-Level Architecture

FindBack is an AI-powered Lost & Found platform built for colleges, public venues, and large events. It coordinates **Owners**, **Finders**, and **Desk Staff/Admins** around a single auditable **Case** lifecycle orchestrated by a 5-agent **LangGraph** state machine.

```
+-------------------------------------------------------------------------+
|                           React 18 Web App                              |
|  Owner Portal  |  Finder Desk  |  Staff Review & Handover  |  Analytics |
+------------------------------------+------------------------------------+
                                     | REST / JSON + Multipart Upload
+------------------------------------v------------------------------------+
|                         FastAPI Backend Layer                           |
|  Auth/Role Context | Privacy Guard Serializers | Pillow PII Redactor    |
+------------------------------------+------------------------------------+
                                     |
+------------------------------------v------------------------------------+
|                   LangGraph 5-Agent Case Orchestrator                   |
|                                                                         |
|  [1. Intake Agent] ---> [2. Matching Agent] ---> [3. Verification Agent]|
|         |                      |                         |              |
|         v                      v                         v              |
|  Missing-detail         CLIP (512-d) +           2-3 Hidden-Detail Qs   |
|  prompts + AI           Sentence Emb (384-d) +   Attempt Limit (<=3)    |
|  tag extraction         Time + Haversine Dist    Staff Escalation Gate  |
|                                                          |              |
|  [5. Recovery Agent] <--- [4. Notification Agent] <--------+              |
|         |                        |                                      |
|  Pickup slot + One-time          In-App Inbox +                         |
|  QR SVG + 6-digit OTP            Email Outbox/SMTP                      |
+------------------------------------+------------------------------------+
                                     |
+------------------------------------v------------------------------------+
|            PostgreSQL + pgvector (with local SQLite fallback)           |
|  users | items | item_embeddings | cases | verification_sessions        |
|  notifications | email_outbox | handovers | audit_logs                  |
+-------------------------------------------------------------------------+
```

### AI & ML Pipeline
- **Image Embeddings (`CLIP ViT-B/32`, 512-d)**: Extracts visual embeddings from redacted item photos (`open_clip`/`transformers` when enabled, deterministic multi-scale spatial color/edge/texture 512-d embedding offline fallback). Stored in `pgvector` (`vector(512)`).
- **Text Embeddings (`all-MiniLM-L6-v2`, 384-d)**: Embeds normalized descriptions + AI-extracted tags (`category`, `colour`, `brand`, `distinguishing_marks`). Stored in `pgvector` (`vector(384)`).
- **LLM Extraction & Verification (`OpenAI` / `Gemini` via HTTP API)**:
  - Extracts structured `category`, `colour`, `brand`, `distinguishing_marks`, `is_high_value`, `contains_id_or_card`, and `hidden_details` (private facts never shown before verification).
  - Generates 2–3 non-public verification questions (contents, scratches, wallpaper, stickers, serials) and scores claimant answers semantically.
  - Includes a deterministic offline heuristic/NLP fallback so tests and demos run reliably without external API keys.

### Case State Machine
`Open` -> `Possible match` -> `Verifying` -> `Approved` -> `Pickup scheduled` -> `Returned`
Branching terminal/review states: `Rejected` (failed verification / max attempts exceeded) and `Escalated` (high-value item, ID document, low-confidence match, or doubtful claim requiring staff review).

### Safety & Privacy Controls
1. **Pre-Verification Redaction**: Claimants NEVER receive the found item's `photo_url` or `hidden_details` while a case is in `Open`, `Possible match`, `Verifying`, `Escalated`, or `Rejected`.
2. **Automatic PII Blurring**: Uploaded photos pass through Pillow GaussianBlur redaction (`privacy.py`) for detected face/ID/card zones (and user/AI-flagged regions) before storage; unredacted originals are never served.
3. **Claim Attempt Limiting & Audit Trail**: Maximum 3 verification attempts per case (`attempt_count >= 3` locks & rejects/escalates). Every state transition, query, redaction, notification, and handover is appended to `audit_logs`.
4. **Staff Approval Gate**: High-value items (`is_high_value`), IDs/cards (`category in {'id_card', 'wallet'}` or `contains_id`), and low-confidence matches (`match_score < 0.72`) cannot auto-approve and require explicit Desk Staff approval.
5. **No Phone Number Sharing**: User phone numbers are never serialized into any report, match, case, or notification payload visible to another user.

---

## 2. Database Schema (PostgreSQL + pgvector)

See [`backend/db/schema.sql`](../backend/db/schema.sql) for the full executable DDL:
- **`users`**: `id`, `name`, `email`, `phone_private` (never shared across users), `role` (`owner` | `finder` | `staff`), `created_at`.
- **`items`**: `id`, `report_type` (`lost` | `found`), `reporter_id`, `status` (`open` | `matched` | `returned` | `closed`), `description`, `category`, `colour`, `brand`, `distinguishing_marks` (JSONB), `hidden_details` (JSONB, private), `user_corrected` (BOOL), `intake_questions` (JSONB), `photo_path`, `redacted_photo_path`, `pii_redacted` (BOOL), `is_high_value` (BOOL), `contains_id` (BOOL), `time_start`, `time_end`, `location_name`, `latitude`, `longitude`, `clip_embedding` (`vector(512)`), `text_embedding` (`vector(384)`), `created_at`.
- **`cases`**: `id`, `lost_item_id`, `found_item_id`, `owner_id`, `finder_id`, `state` (`Open`, `Possible match`, `Verifying`, `Approved`, `Pickup scheduled`, `Returned`, `Rejected`, `Escalated`), `match_score`, `image_similarity`, `text_similarity`, `time_plausibility`, `distance_meters`, `match_reasons` (JSONB), `requires_staff_approval` (BOOL), `staff_reviewer_id`, `staff_decision_note`, `attempt_count`, `max_attempts`, `workflow_trace` (JSONB), `created_at`, `updated_at`, `returned_at`.
- **`verification_sessions`**: `id`, `case_id`, `questions` (JSONB), `answers` (JSONB), `evaluation` (JSONB), `score`, `passed` (BOOL), `attempt_number`, `created_at`.
- **`notifications`**: `id`, `user_id`, `case_id`, `channel` (`in_app` | `email`), `title`, `body`, `is_read`, `metadata` (JSONB), `created_at`.
- **`email_outbox`**: `id`, `recipient_email`, `case_id`, `subject`, `body`, `status`, `created_at`.
- **`handovers`**: `id`, `case_id`, `pickup_location`, `pickup_window_start`, `pickup_window_end`, `qr_token` (unique), `qr_svg`, `otp_code_hash`, `otp_plain_preview` (shown only to verified owner), `used` (BOOL), `confirmed_by_staff_id`, `confirmed_at`, `created_at`.
- **`audit_logs`**: `id`, `case_id`, `actor_id`, `actor_role`, `action`, `details` (JSONB), `created_at`.
