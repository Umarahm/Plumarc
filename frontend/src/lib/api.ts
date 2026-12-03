import "server-only";
import { auth0 } from "@/lib/auth0";
import type { ErrorCode } from "@/lib/manage-errors";
import type { Classification, Role, VersionStatus } from "@/lib/roles";

export type Account = {
  sub: string;
  user_id: string | null;
  membership: { org_id: string; org_name: string; role: string } | null;
  platform_admin: boolean;
  actions: string[];
};

export type CompanyDocument = {
  id: string;
  title: string;
  classification: Classification;
  searchable: boolean;
};

export type Organization = { id: string; name: string };

export type ManagedDocument = {
  id: string;
  title: string;
  classification: Classification;
  roles: Role[];
  latest_status: VersionStatus | null;
  latest_version: number | null;
  published_version: number | null;
};

export type Member = {
  user_id: string;
  user_sub: string;
  display_name: string;
  role: Role;
  manager_id: string | null;
};

export type OrganizationDetail = Organization & {
  members: Member[];
  documents: ManagedDocument[];
};

export type ScanReport = {
  pages: number;
  characters: number;
  passages: number;
  /** Null for files scanned before the content checks existed. */
  trust: number | null;
  needs_review: boolean;
  warnings: string[];
  flagged: { page: number | null; passage: number; reasons: string[]; excerpt: string }[];
  personal_data: Record<string, number>;
};

export type Version = {
  id: string;
  version: number;
  filename: string;
  size_bytes: number;
  sha256: string;
  status: VersionStatus;
  scan_report: ScanReport | null;
  error: string | null;
  uploaded_by: string | null;
  uploader_id: string | null;
  approved_by: string | null;
  created_at: string;
};

export type DocumentDetail = ManagedDocument & { organization: string; versions: Version[] };

export type Passage = {
  chunk_id: number;
  document_id: string;
  title: string;
  classification: Classification;
  page: number | null;
  content: string;
  relevance: number | null;
};

/** A change waiting for the person who asked for it. */
export type PendingAction = { id: string; tool: string; summary: string; expires_at: string };

export type Answer = {
  status: "answered" | "abstained" | "unavailable" | "denied" | "confirmation_required";
  reason:
    | "no_evidence"
    | "not_verified"
    | "restricted_only"
    | "not_configured"
    | "provider"
    | "other_persons_record"
    | "not_allowed"
    | "needs_details"
    | "record_problem"
    | null;
  /** `source` is the 1-based position in `sources`; `quote` is text inside it. */
  claims: { text: string; source: number; quote: string }[];
  sources: Passage[];
  /** How it was produced. All empty when no model was asked. */
  model: string | null;
  route: "standard" | "strong" | null;
  route_reason: string | null;
  cached: boolean;
  /** Set when a company tool answered instead of the documents. */
  tool: string | null;
  lines: string[];
  action: PendingAction | null;
};

export type Failure = "expired" | "forbidden" | "not-found" | "unavailable";

export type Loaded<T> = { status: "ok"; data: T } | { status: Failure };

export type Sent<T> = { ok: true; data: T } | { ok: false; error: ErrorCode };

/** One request to the backend: a JSON body, or form data for files. */
export type BackendRequest = {
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  path: string;
  body?: unknown;
};

// These load models on first use, and asking also waits for the provider.
const SLOW_PATHS = new Set(["/v1/search", "/v1/ask"]);

class BackendError extends Error {
  constructor(
    readonly status: number,
    path: string,
    readonly detail?: unknown,
  ) {
    super(`${path} returned ${status}`);
  }
}

async function accessToken(): Promise<string | null> {
  try {
    return (await auth0.getAccessToken()).token;
  } catch (error) {
    console.error("Access token unavailable:", (error as Error).message);
    return null;
  }
}

async function call<T>(token: string, { method, path, body }: BackendRequest): Promise<T> {
  const isForm = body instanceof FormData;
  const response = await fetch(`${process.env.API_URL}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      // fetch sets the multipart boundary itself.
      ...(body === undefined || isForm ? {} : { "Content-Type": "application/json" }),
    },
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    signal: AbortSignal.timeout(isForm || SLOW_PATHS.has(path) ? 60_000 : 8_000),
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new BackendError(response.status, path, detail);
  }
  return (response.status === 204 ? null : await response.json()) as T;
}

function failure(error: unknown): Failure {
  const status = error instanceof BackendError ? error.status : 0;
  if (status === 401) return "expired";
  if (status === 403) return "forbidden";
  if (status === 404) return "not-found";
  console.error("Backend request failed:", (error as Error).message);
  return "unavailable";
}

export async function load<T>(path: string): Promise<Loaded<T>> {
  const token = await accessToken();
  if (!token) return { status: "expired" };
  try {
    return { status: "ok", data: await call<T>(token, { method: "GET", path }) };
  } catch (error) {
    return { status: failure(error) };
  }
}

// Reasons the backend may name. Anything else is never shown.
const REASONS = [
  "name_taken",
  "already_member",
  "own_membership",
  "own_upload",
  "not_pending",
  "not_waiting",
  "flagged",
  "wrong_state",
  "action_expired",
  "overlapping_leave",
  "insufficient_balance",
  "bad_dates",
  "not_a_manager",
  "blocked",
  "duplicate_file",
  "try_again",
  "unsupported_file",
  "file_too_large",
] as const;

/** Performs a change or a search, and says why when it fails. */
export async function send<T = unknown>(request: BackendRequest): Promise<Sent<T>> {
  const token = await accessToken();
  if (!token) return { ok: false, error: "expired" };
  try {
    return { ok: true, data: await call<T>(token, request) };
  } catch (error) {
    if (error instanceof BackendError) {
      const named = REASONS.find((reason) => reason === error.detail);
      if (named) return { ok: false, error: named };
      if (error.status === 422) return { ok: false, error: "invalid" };
    }
    const reason = failure(error);
    return { ok: false, error: reason === "not-found" ? "not_found" : reason };
  }
}
