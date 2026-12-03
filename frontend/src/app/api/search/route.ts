import type { Passage } from "@/lib/api";
import { queryRoute } from "@/lib/query-route";

export const POST = (request: Request) => queryRoute<Passage[]>(request, "/v1/search");
