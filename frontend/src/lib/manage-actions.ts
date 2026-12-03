// Turns a submitted management form into one backend request.
import type { BackendRequest } from "@/lib/api";

export type ManageAction = BackendRequest & {
  /** Page to return to. `done` replaces it after success. */
  back: string;
  done?: string;
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export const MANAGE_API = "/v1/admin/organizations";

export const isId = (value: unknown): value is string =>
  typeof value === "string" && UUID.test(value);

export function parseAction(form: FormData): ManageAction | null {
  const text = (name: string) => {
    const value = form.get(name);
    return typeof value === "string" ? value : "";
  };
  const intent = text("intent");

  if (intent === "organization.create") {
    return { method: "POST", path: MANAGE_API, body: { name: text("name") }, back: "/manage" };
  }

  if (intent === "action.confirm" || intent === "action.cancel") {
    const id = text("action_id");
    if (!isId(id)) return null;
    // The last part of the intent is the route name; the line above limits it.
    const verb = intent.slice("action.".length);
    return { method: "POST", path: `/v1/actions/${id}/${verb}`, back: "/ask" };
  }

  // Ids go into URLs, so anything that is not an id is rejected here.
  const org = text("org_id");
  if (!isId(org)) return null;
  const path = `${MANAGE_API}/${org}`;
  const back = `/manage/${org}`;

  const member = isId(text("user_id")) ? `${path}/members/${text("user_id")}` : null;
  const documentId = text("document_id");
  const document = isId(documentId) ? `${path}/documents/${documentId}` : null;
  const documentBack = `${back}/documents/${documentId}`;
  const documentBody = () => ({
    title: text("title"),
    classification: text("classification"),
    roles: form.getAll("roles"),
  });

  switch (intent) {
    case "organization.delete":
      if (text("confirm") !== "yes") return null;
      return { method: "DELETE", path, back: `${back}?tab=settings`, done: "/manage" };
    case "member.add": {
      const body = {
        user_sub: text("user_sub"),
        display_name: text("display_name"),
        role: text("role"),
      };
      return { method: "POST", path: `${path}/members`, body, back: `${back}?tab=people` };
    }
    case "member.role":
      return member
        ? { method: "PATCH", path: member, body: { role: text("role") }, back: `${back}?tab=people` }
        : null;
    case "member.manager": {
      const manager = text("manager_id");
      if (!member || (manager && !isId(manager))) return null;
      return {
        method: "PUT",
        path: `${member}/manager`,
        body: { manager_id: manager || null },
        back: `${back}?tab=people`,
      };
    }
    case "member.remove":
      return member ? { method: "DELETE", path: member, back: `${back}?tab=people` } : null;
    case "document.create":
      return { method: "POST", path: `${path}/documents`, body: documentBody(), back };
    case "document.update":
      return document
        ? { method: "PUT", path: document, body: documentBody(), back: documentBack }
        : null;
    case "document.delete":
      return document
        ? { method: "DELETE", path: document, back: documentBack, done: back }
        : null;
    case "version.retry":
    case "version.withdraw":
    case "version.restore": {
      const version = text("version_id");
      if (!document || !isId(version)) return null;
      return {
        method: "POST",
        // The last part of the intent is the route name; the cases above limit it.
        path: `${document}/versions/${version}/${intent.slice("version.".length)}`,
        back: documentBack,
      };
    }
    case "version.decide": {
      const version = text("version_id");
      if (!document || !isId(version)) return null;
      return {
        method: "POST",
        path: `${document}/versions/${version}/decision`,
        body: {
          decision: text("decision"),
          accept_findings: text("accept_findings") === "yes",
        },
        back: documentBack,
      };
    }
    default:
      return null;
  }
}
