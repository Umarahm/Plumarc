import { beforeEach, describe, expect, it, vi } from "vitest";
import { load, send } from "@/lib/api";

const auth0 = vi.hoisted(() => ({ getAccessToken: vi.fn() }));
vi.mock("@/lib/auth0", () => ({ auth0 }));
vi.mock("server-only", () => ({}));

const fetchMock = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock.mockReset());
  vi.stubEnv("API_URL", "http://api.test");
  vi.spyOn(console, "error").mockImplementation(() => {});
  auth0.getAccessToken.mockReset().mockResolvedValue({ token: "secret-token" });
});

describe("load", () => {
  it("sends the token and returns the data", async () => {
    fetchMock.mockResolvedValue(Response.json([1]));
    expect(await load("/v1/documents")).toEqual({ status: "ok", data: [1] });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://api.test/v1/documents");
    expect(init.headers).toEqual({ Authorization: "Bearer secret-token" });
  });

  it("reports an expired session without calling the backend", async () => {
    auth0.getAccessToken.mockRejectedValue(new Error("expired"));
    expect(await load("/v1/me")).toEqual({ status: "expired" });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    [401, "expired"],
    [403, "forbidden"],
    [404, "not-found"],
    [503, "unavailable"],
  ])("maps %i to %s", async (status, expected) => {
    fetchMock.mockResolvedValue(new Response(null, { status }));
    expect(await load("/v1/me")).toEqual({ status: expected });
  });

  it("reports unavailable on a network error", async () => {
    fetchMock.mockRejectedValue(new TypeError("offline"));
    expect(await load("/v1/me")).toEqual({ status: "unavailable" });
  });
});

describe("send", () => {
  it("accepts an empty success", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    expect(await send({ method: "DELETE", path: "/x" })).toEqual({ ok: true, data: null });
  });

  it("lets fetch set the multipart header for files", async () => {
    fetchMock.mockResolvedValue(Response.json({ id: "1" }, { status: 201 }));
    const body = new FormData();
    await send({ method: "POST", path: "/x", body });
    const init = fetchMock.mock.calls[0][1];
    expect(init.headers).not.toHaveProperty("Content-Type");
    expect(init.body).toBe(body);
  });

  it.each([
    [409, { detail: "own_upload" }, "own_upload"],
    [422, { detail: "blocked" }, "blocked"],
    [409, { detail: "flagged" }, "flagged"],
    [409, { detail: "wrong_state" }, "wrong_state"],
    [409, { detail: "insufficient_balance" }, "insufficient_balance"],
    [409, { detail: "action_expired" }, "action_expired"],
    [413, { detail: "file_too_large" }, "file_too_large"],
    [422, { detail: "unsupported_file" }, "unsupported_file"],
    [422, { detail: [{ loc: [] }] }, "invalid"],
    [409, { detail: "<script>" }, "unavailable"],
    [403, {}, "forbidden"],
    [404, {}, "not_found"],
    [503, {}, "unavailable"],
  ])("reports a %i %j as %s", async (status, body, error) => {
    fetchMock.mockResolvedValue(Response.json(body, { status }));
    expect(await send({ method: "POST", path: "/x", body: {} })).toEqual({ ok: false, error });
  });
});
