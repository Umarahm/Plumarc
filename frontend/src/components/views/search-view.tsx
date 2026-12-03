"use client";

import { QueryForm } from "@/components/query/query-form";
import { useQuery } from "@/components/query/use-query";
import { SourceCard } from "@/components/source-card";
import type { Passage } from "@/lib/api";

export function SearchView({ csrfToken }: { csrfToken: string }) {
  const search = useQuery<Passage[]>("/api/search", csrfToken);

  return (
    <div className="flex flex-col gap-4">
      <QueryForm
        query={search}
        label="What are you looking for"
        placeholder="How many leave days do I get?"
        action="Search"
        busy="Searching the documents your role can open"
      />
      <div aria-live="polite">
        {search.result && (
          <SearchResults query={search.result.query} passages={search.result.data} />
        )}
      </div>
    </div>
  );
}

export function SearchResults({ query, passages }: { query: string; passages: Passage[] }) {
  if (passages.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        Nothing found in the documents your role can open
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-muted-foreground">
        Closest passages to &quot;{query}&quot;, best first
      </p>
      <ol className="flex flex-col gap-3">
        {passages.map((passage, index) => (
          <li key={passage.chunk_id}>
            <SourceCard passage={passage} number={index + 1} />
          </li>
        ))}
      </ol>
    </div>
  );
}
