"use client";

import { StatefulButton } from "@/components/motion/stateful-button";
import type { useQuery } from "@/components/query/use-query";
import { Alert, AlertDescription } from "@/components/reui/alert";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";

/** The search box, its button, and the waiting and error states under it. */
export function QueryForm({
  query,
  label,
  placeholder,
  action,
  busy,
}: {
  query: ReturnType<typeof useQuery<unknown>>;
  label: string;
  placeholder: string;
  action: string;
  /** What is happening while someone waits. */
  busy: string;
}) {
  return (
    <>
      <form onSubmit={query.submit} role="search" className="flex flex-wrap gap-2">
        <label className="min-w-0 flex-1 basis-64">
          <span className="sr-only">{label}</span>
          <Input
            type="search"
            required
            minLength={2}
            maxLength={500}
            placeholder={placeholder}
            value={query.query}
            onChange={(event) => query.change(event.target.value)}
            className="h-10"
          />
        </label>
        <StatefulButton type="submit" size="lg" state={query.state} loadingText={action}>
          {action}
        </StatefulButton>
      </form>

      {query.state === "loading" && (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner aria-hidden />
          {busy}
        </p>
      )}
      {query.error && (
        <Alert variant="destructive">
          <AlertDescription className="col-span-2 col-start-1">{query.error}</AlertDescription>
        </Alert>
      )}
    </>
  );
}
