import type { Answer } from "@/lib/api";
import { queryRoute } from "@/lib/query-route";

export const POST = (request: Request) => queryRoute<Answer>(request, "/v1/ask");
