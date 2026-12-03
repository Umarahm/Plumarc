-- Keyword search over passages, to combine with vector search. Run once, after
-- the ingestion migration, as the owner.
begin;

alter table plumarc.document_chunks
    add column tsv tsvector generated always as (to_tsvector('english', content)) stored;

create index document_chunks_tsv on plumarc.document_chunks using gin (tsv);

commit;
