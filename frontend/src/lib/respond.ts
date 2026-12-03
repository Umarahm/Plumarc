import type { Sent } from "@/lib/api";
import type { ErrorCode } from "@/lib/manage-errors";

export type FormResult =
  | { ok: true; redirect?: string; queued: boolean }
  | { ok: false; error: ErrorCode };

/** JSON for the enhanced form, or a redirect when the browser submitted it itself. */
export function formResponse(
  request: Request,
  sent: Sent<unknown>,
  page: { back: string; done?: string },
): Response {
  if (request.headers.get("accept")?.includes("application/json")) {
    const result: FormResult = sent.ok
      ? {
          ok: true,
          redirect: page.done,
          queued: (sent.data as { queued?: boolean } | null)?.queued !== false,
        }
      : { ok: false, error: sent.error };
    return Response.json(result);
  }
  const separator = page.back.includes("?") ? "&" : "?";
  const location = sent.ok
    ? (page.done ?? page.back)
    : `${page.back}${separator}error=${sent.error}`;
  // 303 makes the browser load the page with GET, so a reload repeats nothing.
  return new Response(null, { status: 303, headers: { Location: location } });
}
