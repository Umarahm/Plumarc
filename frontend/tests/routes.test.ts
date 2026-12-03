import { beforeEach, describe, expect, it, vi } from "vitest";
import { POST as manage } from "@/app/api/manage/route";
import { POST as askRoute } from "@/app/api/ask/route";
import { POST as searchRoute } from "@/app/api/search/route";
import { POST as upload } from "@/app/api/upload/route";
import { submitForm } from "@/components/forms/action-form";
import { postQuery } from "@/components/query/use-query";
import { parseAction } from "@/lib/manage-actions";
import { errorMessage, ERROR_MESSAGES } from "@/lib/manage-errors";
import { THEME_SCRIPT } from "@/lib/theme";

const auth0 = vi.hoisted(() => ({ getAccessToken: vi.fn() }));
vi.mock("@/lib/auth0", () => ({ auth0 }));
vi.mock("server-only", () => ({}));

const ORG = "10000000-0000-0000-0000-000000000001";
const ITEM = "20000000-0000-0000-0000-000000000002";
const BASE = `/v1/admin/organizations/${ORG}`;
const fetchMock = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock.mockReset());
  vi.stubEnv("API_URL", "http://api.test");
  vi.spyOn(console, "error").mockImplementation(() => {});
  auth0.getAccessToken.mockReset().mockResolvedValue({ token: "t" });
});

function form(values: Record<string, string>, roles: string[] = []) {
  const data = new FormData();
  for (const [name, value] of Object.entries(values)) data.set(name, value);
  for (const role of roles) data.append("roles", role);
  return data;
}

const request = (path: string, body: BodyInit, json = false) =>
  new Request(`http://localhost${path}`, {
    method: "POST",
    body,
    headers: json ? { accept: "application/json" } : {},
  });

describe("parseAction", () => {
  const ids = { org_id: ORG, user_id: ITEM, document_id: ITEM, version_id: ITEM };

  it.each([
    ["member.add", "POST", `${BASE}/members`],
    ["member.role", "PATCH", `${BASE}/members/${ITEM}`],
    ["member.remove", "DELETE", `${BASE}/members/${ITEM}`],
    ["member.manager", "PUT", `${BASE}/members/${ITEM}/manager`],
    ["document.create", "POST", `${BASE}/documents`],
    ["document.update", "PUT", `${BASE}/documents/${ITEM}`],
    ["document.delete", "DELETE", `${BASE}/documents/${ITEM}`],
    ["version.decide", "POST", `${BASE}/documents/${ITEM}/versions/${ITEM}/decision`],
    ["version.retry", "POST", `${BASE}/documents/${ITEM}/versions/${ITEM}/retry`],
    ["version.withdraw", "POST", `${BASE}/documents/${ITEM}/versions/${ITEM}/withdraw`],
    ["version.restore", "POST", `${BASE}/documents/${ITEM}/versions/${ITEM}/restore`],
  ])("maps %s", (intent, method, path) => {
    expect(parseAction(form({ intent, ...ids }))).toMatchObject({ method, path });
  });

  it("confirms findings only when the box was ticked", () => {
    const decide = (extra: Record<string, string>) =>
      parseAction(form({ intent: "version.decide", decision: "approve", ...ids, ...extra }))?.body;
    expect(decide({})).toEqual({ decision: "approve", accept_findings: false });
    expect(decide({ accept_findings: "yes" })).toEqual({
      decision: "approve",
      accept_findings: true,
    });
  });

  it("confirms or cancels one action, by id only", () => {
    for (const verb of ["confirm", "cancel"]) {
      const made = parseAction(form({ intent: `action.${verb}`, action_id: ITEM }));
      expect(made).toEqual({ method: "POST", path: `/v1/actions/${ITEM}/${verb}`, back: "/ask" });
    }
    for (const bad of ["", "../admin", `${ITEM}/confirm`]) {
      expect(parseAction(form({ intent: "action.confirm", action_id: bad }))).toBeNull();
    }
  });

  it("clears a manager with an empty value and refuses a malformed one", () => {
    const set = (manager_id: string) =>
      parseAction(form({ intent: "member.manager", ...ids, manager_id }));
    expect(set("")?.body).toEqual({ manager_id: null });
    expect(set(ITEM)?.body).toEqual({ manager_id: ITEM });
    expect(set("../x")).toBeNull();
  });

  it("sends every ticked role", () => {
    const data = form(
      { intent: "document.create", org_id: ORG, title: "T", classification: "public" },
      ["hr", "intern"],
    );
    expect(parseAction(data)?.body).toEqual({
      title: "T",
      classification: "public",
      roles: ["hr", "intern"],
    });
  });

  it("returns to the page the change was made on", () => {
    expect(parseAction(form({ intent: "member.add", org_id: ORG }))?.back).toBe(
      `/manage/${ORG}?tab=people`,
    );
    expect(parseAction(form({ intent: "document.delete", ...ids }))?.done).toBe(`/manage/${ORG}`);
  });

  it("requires confirmation to delete an organization", () => {
    expect(parseAction(form({ intent: "organization.delete", org_id: ORG }))).toBeNull();
    const confirmed = form({ intent: "organization.delete", org_id: ORG, confirm: "yes" });
    expect(parseAction(confirmed)).toMatchObject({ method: "DELETE", done: "/manage" });
  });

  it.each(["", "../../health", `${ORG}/members`, "https://evil.example"])(
    "rejects the id %j wherever it is used",
    (bad) => {
      const attempts: Record<string, string>[] = [
        { intent: "member.add", org_id: bad },
        { intent: "member.remove", org_id: ORG, user_id: bad },
        { intent: "document.delete", org_id: ORG, document_id: bad },
        { intent: "version.decide", org_id: ORG, document_id: bad, version_id: ITEM },
        { intent: "version.decide", org_id: ORG, document_id: ITEM, version_id: bad },
      ];
      for (const data of attempts) expect(parseAction(form(data))).toBeNull();
    },
  );

  it("rejects an unknown intent", () => {
    expect(parseAction(form({ intent: "user.promote", org_id: ORG }))).toBeNull();
  });
});

describe("POST /api/manage", () => {
  const create = () => form({ intent: "organization.create", name: "Acme" });

  it("redirects a plain browser post with 303", async () => {
    fetchMock.mockResolvedValue(Response.json({ id: ORG }, { status: 201 }));
    const response = await manage(request("/api/manage", create()));
    expect(response.status).toBe(303);
    expect(response.headers.get("location")).toBe("/manage");
  });

  it("answers the enhanced form with JSON", async () => {
    fetchMock.mockResolvedValue(Response.json({ id: ORG, queued: false }, { status: 201 }));
    const response = await manage(request("/api/manage", create(), true));
    expect(await response.json()).toEqual({ ok: true, queued: false });
  });

  it("reports a failure in both forms", async () => {
    fetchMock.mockImplementation(async () =>
      Response.json({ detail: "name_taken" }, { status: 409 }),
    );
    const plain = await manage(request("/api/manage", create()));
    expect(plain.headers.get("location")).toBe("/manage?error=name_taken");
    const json = await manage(request("/api/manage", create(), true));
    expect(await json.json()).toEqual({ ok: false, error: "name_taken" });
  });

  it("keeps the tab when adding an error to the address", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 503 }));
    const response = await manage(
      request("/api/manage", form({ intent: "member.add", org_id: ORG })),
    );
    expect(response.headers.get("location")).toBe(
      `/manage/${ORG}?tab=people&error=unavailable`,
    );
  });

  it("rejects an unusable form without calling the backend", async () => {
    expect((await manage(request("/api/manage", form({ intent: "nope" })))).status).toBe(400);
    expect((await manage(request("/api/manage", "{}"))).status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("POST /api/upload", () => {
  function body(file: File | string, org = ORG) {
    const data = form({ org_id: org, document_id: ITEM });
    data.set("file", file);
    return data;
  }

  it("forwards the file to the document", async () => {
    fetchMock.mockResolvedValue(Response.json({ id: ITEM, queued: true }, { status: 201 }));
    const response = await upload(
      request("/api/upload", body(new File(["hi"], "a.txt")), true),
    );
    expect(await response.json()).toEqual({ ok: true, queued: true });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`http://api.test${BASE}/documents/${ITEM}/versions`);
    expect((init.body.get("file") as File).name).toBe("a.txt");
  });

  it("refuses a file over the limit before sending it", async () => {
    const big = new File([new Uint8Array(10 * 1024 * 1024 + 1)], "big.txt");
    const response = await upload(request("/api/upload", body(big), true));
    expect(await response.json()).toEqual({ ok: false, error: "file_too_large" });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    ["no file", () => body("text")],
    ["a bad id", () => body(new File(["x"], "a.txt"), "../x")],
  ])("rejects %s", async (_, make) => {
    expect((await upload(request("/api/upload", make()))).status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("POST /api/search", () => {
  it("passes the question to the backend and is never cached", async () => {
    fetchMock.mockResolvedValue(Response.json([]));
    const response = await searchRoute(
      request("/api/search", JSON.stringify({ query: "leave" })),
    );
    expect(await response.json()).toEqual({ ok: true, data: [] });
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(fetchMock.mock.calls[0][1].body).toBe('{"query":"leave"}');
  });

  it.each(["", "{}", '{"query":5}'])("rejects the body %j", async (body) => {
    expect((await searchRoute(request("/api/search", body))).status).toBe(400);
  });
});

describe("POST /api/ask", () => {
  it("passes the question to the answering route and gives it time", async () => {
    const answer = { status: "abstained", reason: "no_evidence", claims: [], sources: [] };
    fetchMock.mockResolvedValue(Response.json(answer));
    const timeout = vi.spyOn(AbortSignal, "timeout");
    const response = await askRoute(request("/api/ask", JSON.stringify({ query: "hours" })));
    expect(await response.json()).toEqual({ ok: true, data: answer });
    expect(fetchMock.mock.calls[0][0]).toBe("http://api.test/v1/ask");
    expect(timeout).toHaveBeenCalledWith(60_000);
  });

  it("rejects a missing question", async () => {
    expect((await askRoute(request("/api/ask", "{}"))).status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("browser requests", () => {
  it("send the CSRF token as a header", async () => {
    fetchMock.mockImplementation(async () => Response.json({ ok: true, queued: true }));
    await submitForm("/api/manage", "token-123", new FormData());
    await postQuery("/api/ask", "leave", "token-123");
    for (const [, init] of fetchMock.mock.calls) {
      expect(init.headers["x-csrf-token"]).toBe("token-123");
    }
  });

  it.each([
    [403, "expired"],
    [500, "unavailable"],
  ])("turn a %i into %s", async (status, error) => {
    fetchMock.mockImplementation(async () => new Response("no", { status }));
    expect(await submitForm("/api/manage", "t", new FormData())).toEqual({ ok: false, error });
    expect(await postQuery("/api/search", "leave", "t")).toEqual({ ok: false, error });
  });

  it("report a network failure", async () => {
    fetchMock.mockRejectedValue(new TypeError("offline"));
    expect(await submitForm("/api/manage", "t", new FormData())).toEqual({
      ok: false,
      error: "unavailable",
    });
  });
});

describe("error messages", () => {
  it("never show text taken from the URL", () => {
    expect(errorMessage(undefined)).toBeNull();
    expect(errorMessage("invalid")).toBe(ERROR_MESSAGES.invalid);
    for (const value of ["<b>x</b>", "toString", ["invalid"]]) {
      expect(errorMessage(value)).toBe(ERROR_MESSAGES.unavailable);
    }
  });
});

describe("theme script", () => {
  const run = (saved: string | null, system: boolean, blocked = false) => {
    let dark: boolean | undefined;
    new Function("localStorage", "matchMedia", "document", THEME_SCRIPT)(
      {
        getItem: () => {
          if (blocked) throw new Error("blocked");
          return saved;
        },
      },
      () => ({ matches: system }),
      { documentElement: { classList: { toggle: (_: string, on: boolean) => (dark = on) } } },
    );
    return dark;
  };

  it("prefers the saved choice, otherwise follows the system", () => {
    expect(run("dark", false)).toBe(true);
    expect(run("light", true)).toBe(false);
    expect(run(null, true)).toBe(true);
    expect(run(null, false, true)).toBe(false);
  });
});
