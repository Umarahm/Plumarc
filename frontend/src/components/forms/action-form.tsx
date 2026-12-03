"use client";

import { useRouter } from "next/navigation";
import { createContext, useContext, useRef, useState } from "react";
import { StatefulButton, type ButtonState } from "@/components/motion/stateful-button";
import { Alert, AlertDescription } from "@/components/reui/alert";
import type { Button } from "@/components/ui/button";
import { CSRF_FIELD, CSRF_HEADER } from "@/lib/csrf-names";
import { errorMessage } from "@/lib/manage-errors";
import type { FormResult } from "@/lib/respond";

/** Lets a form close the dialog it sits in. */
export const CloseContext = createContext<() => void>(() => {});
const StateContext = createContext<ButtonState>("idle");

// Long enough to read "Saved" before the dialog closes or the label returns.
const SHOW_RESULT_MS = 900;

export async function submitForm(
  url: string,
  csrfToken: string,
  body: FormData,
): Promise<FormResult> {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { [CSRF_HEADER]: csrfToken, Accept: "application/json" },
      body,
    });
    // The CSRF check answers 403 when the session is gone or has changed.
    if (response.status === 403) return { ok: false, error: "expired" };
    if (!response.ok) return { ok: false, error: "unavailable" };
    return (await response.json()) as FormResult;
  } catch {
    return { ok: false, error: "unavailable" };
  }
}

/**
 * A form posted in the background, so its button can show progress. Without
 * JavaScript the browser posts it normally and follows the redirect.
 */
export function ActionForm({
  action = "/api/manage",
  csrfToken,
  intent,
  ids = {},
  reset = false,
  onDone,
  encType,
  className,
  children,
}: {
  action?: string;
  csrfToken: string;
  intent?: string;
  ids?: Record<string, string>;
  /** Empty the fields after success. */
  reset?: boolean;
  onDone?: () => void;
  encType?: "multipart/form-data";
  className?: string;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const close = useContext(CloseContext);
  const [state, setState] = useState<ButtonState>("idle");
  const [message, setMessage] = useState<{ error: boolean; text: string } | null>(null);
  const busy = useRef(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current) return;
    busy.current = true;
    const form = event.currentTarget;
    const body = new FormData(form, (event.nativeEvent as SubmitEvent).submitter);
    setState("loading");
    setMessage(null);

    const result = await submitForm(action, csrfToken, body);
    if (!result.ok) {
      setState("error");
      setMessage({ error: true, text: errorMessage(result.error)! });
      busy.current = false;
      return;
    }

    setState("success");
    if (!result.queued) {
      setMessage({ error: false, text: "Saved. Processing starts once the queue is reachable" });
    }
    setTimeout(() => {
      busy.current = false;
      setState("idle");
      if (reset) form.reset();
      if (result.redirect) router.push(result.redirect);
      router.refresh();
      close();
      onDone?.();
    }, SHOW_RESULT_MS);
  }

  return (
    <form
      method="post"
      action={action}
      encType={encType}
      onSubmit={onSubmit}
      className={className}
    >
      <input type="hidden" name={CSRF_FIELD} value={csrfToken} />
      {intent && <input type="hidden" name="intent" value={intent} />}
      {Object.entries(ids).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      <StateContext value={state}>{children}</StateContext>
      {message && (
        <Alert variant={message.error ? "destructive" : "info"} className="basis-full">
          <AlertDescription className="col-start-1 col-span-2">{message.text}</AlertDescription>
        </Alert>
      )}
    </form>
  );
}

/** The submit button of an ActionForm, showing idle, saving, saved or failed. */
export function SubmitButton(
  props: Omit<React.ComponentProps<typeof Button>, "children" | "type"> & {
    children: string;
    loadingText?: string;
    successText?: string;
  },
) {
  return <StatefulButton type="submit" state={useContext(StateContext)} {...props} />;
}
