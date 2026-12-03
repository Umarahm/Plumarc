import { send } from "@/lib/api";
import { isId, MANAGE_API } from "@/lib/manage-actions";
import { formResponse } from "@/lib/respond";
import { MAX_FILE_BYTES } from "@/lib/upload";

// proxy.ts has already checked the session, origin and CSRF token.
export async function POST(request: Request) {
  const form = await request.formData().catch(() => null);
  const org = form?.get("org_id");
  const document = form?.get("document_id");
  const file = form?.get("file");
  if (!isId(org) || !isId(document) || !(file instanceof File)) {
    return new Response("Bad request", { status: 400 });
  }
  const back = `/manage/${org}/documents/${document}`;
  if (file.size > MAX_FILE_BYTES) {
    return formResponse(request, { ok: false, error: "file_too_large" }, { back });
  }

  const body = new FormData();
  body.set("file", file, file.name);
  const sent = await send({
    method: "POST",
    path: `${MANAGE_API}/${org}/documents/${document}/versions`,
    body,
  });
  return formResponse(request, sent, { back });
}
