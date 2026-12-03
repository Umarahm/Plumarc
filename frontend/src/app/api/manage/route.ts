import { send } from "@/lib/api";
import { parseAction } from "@/lib/manage-actions";
import { formResponse } from "@/lib/respond";

// proxy.ts has already checked the session, origin and CSRF token. The backend
// checks that the user may make the change.
export async function POST(request: Request) {
  const form = await request.formData().catch(() => null);
  const action = form && parseAction(form);
  if (!action) return new Response("Bad request", { status: 400 });

  return formResponse(request, await send(action), action);
}
