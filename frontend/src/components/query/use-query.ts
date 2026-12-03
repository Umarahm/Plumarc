"use client";

import { useState } from "react";
import type { ButtonState } from "@/components/motion/stateful-button";
import type { Sent } from "@/lib/api";
import { CSRF_HEADER } from "@/lib/csrf-names";
import { errorMessage, type ErrorCode } from "@/lib/manage-errors";

export async function postQuery<T>(
  url: string,
  query: string,
  csrfToken: string,
): Promise<Sent<T>> {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { [CSRF_HEADER]: csrfToken, "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
    // The CSRF check answers 403 when the session is gone or has changed.
    if (response.status === 403) return { ok: false, error: "expired" };
    if (!response.ok) return { ok: false, error: "unavailable" };
    return await response.json();
  } catch {
    return { ok: false, error: "unavailable" };
  }
}

const QUERY_ERRORS: Partial<Record<ErrorCode, string>> = {
  invalid: "Type between 2 and 500 characters",
  unavailable: "The service did not respond. Try again in a moment",
};

/** State shared by the pages where someone types and gets documents back. */
export function useQuery<T>(url: string, csrfToken: string) {
  const [query, setQuery] = useState("");
  const [state, setState] = useState<ButtonState>("idle");
  const [result, setResult] = useState<{ query: string; data: T } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (state === "loading") return;
    setState("loading");
    setError(null);
    setResult(null); // an old result must not sit under a new question
    const sent = await postQuery<T>(url, query, csrfToken);
    if (sent.ok) {
      setResult({ query, data: sent.data });
      setState("idle");
    } else {
      setError(QUERY_ERRORS[sent.error] ?? errorMessage(sent.error));
      setState("error");
    }
  }

  function change(value: string) {
    setQuery(value);
    if (state !== "loading") setState("idle");
  }

  return { query, change, state, result, error, submit };
}
