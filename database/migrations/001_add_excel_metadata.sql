-- Adds structured Excel metadata for already-created databases.
ALTER TABLE documents
ADD COLUMN IF NOT EXISTS excel_metadata JSONB;

