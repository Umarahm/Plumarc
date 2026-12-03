import { send } from "@/lib/api";

/**
 * Forwards a typed question to the backend. A POST, so what people type stays out
 * of URLs and access logs. proxy.ts has already checked the session, origin and
 * CSRF token.
 */
export async function queryRoute<T>(request: Request, path: string): Promise<Response> {
  const query = (await request.json().catch(() => null))?.query;
  if (typeof query !== "string") return new Response("Bad request", { status: 400 });

  const sent = await send<T>({ method: "POST", path, body: { query } });
  return Response.json(sent, { headers: { "Cache-Control": "no-store" } });
}
