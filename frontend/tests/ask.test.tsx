import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { SourceCard } from "@/components/source-card";
import { AnswerResult, AskView } from "@/components/views/ask-view";
import { SearchResults } from "@/components/views/search-view";
import type { Answer, Passage } from "@/lib/api";
import { highlight } from "@/lib/highlight";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push() {}, refresh() {} }) }));

const access = { org_id: "o", org_name: "Northwind", role: "intern" };
const passage: Passage = {
  chunk_id: 7,
  document_id: "d",
  title: "Office timings",
  classification: "internal",
  page: 2,
  content: "The office opens at 9:30 and closes at 6:30.",
  relevance: 0.9,
};

const marked = (text: string, quotes: string[]) =>
  highlight(text, quotes)
    .map((part) => (part.marked ? `[${part.text}]` : part.text))
    .join("");

describe("highlight", () => {
  it.each([
    [["cde"], "ab[cde]fgh"],
    [["fg", "ab"], "[ab]cde[fg]h"],
    [["bcd", "cde"], "a[bcde]fgh"],
    [["bc", "de"], "a[bcde]fgh"],
    [["bcdef", "cd"], "a[bcdef]gh"],
    [["cd", "cd"], "ab[cd]efgh"],
    [["zzz", ""], "abcdefgh"],
  ])("marks %j", (quotes, expected) => {
    expect(marked("abcdefgh", quotes)).toBe(expected);
  });
});

describe("source card", () => {
  it("marks the quoted words and shows quoted sources in full", () => {
    const html = renderToStaticMarkup(
      <SourceCard passage={passage} number={1} quotes={["opens at 9:30"]} />,
    );
    expect(html).toMatch(/<mark[^>]*>opens at 9:30<\/mark>/);
    expect(html).not.toContain("line-clamp");
    expect(html).toContain("Page 2");
  });

  it("drops heading marks and still finds a quote that spans one", () => {
    const heading = { ...passage, content: "# Office hours\nOpens at 9:30. Code #12 stays." };
    const html = renderToStaticMarkup(
      <SourceCard passage={heading} number={1} quotes={["# Office hours\nOpens at 9:30."]} />,
    );
    expect(html).toMatch(/<mark[^>]*>Office hours\nOpens at 9:30\.<\/mark>/);
    expect(html).toContain("Code #12 stays.");
  });

  it("never treats document text as markup", () => {
    const hostile = { ...passage, content: '<img src="https://evil.example/x">' };
    const html = renderToStaticMarkup(<SourceCard passage={hostile} number={1} />);
    expect(html).not.toContain("<img");
  });
});

describe("answers", () => {
  const render = (answer: Answer) =>
    renderToStaticMarkup(<AnswerResult answer={answer} access={access} csrfToken="token-1" />);
  const unmade = {
    model: null,
    route: null,
    route_reason: null,
    cached: false,
    tool: null,
    lines: [],
    action: null,
  };
  const answered: Answer = {
    ...unmade,
    status: "answered",
    reason: null,
    claims: [{ text: "The office opens at 9:30.", source: 1, quote: "opens at 9:30" }],
    sources: [passage],
  };

  it("shows each sentence with a citation, its quote and whose access answered", () => {
    const html = render(answered);
    expect(html).toContain("The office opens at 9:30.");
    expect(html).toContain('aria-label="Show source 1"');
    expect(html).toMatch(/<mark[^>]*>opens at 9:30<\/mark>/);
    expect(html).toContain("Northwind");
  });

  it.each([
    ["abstained", "no_evidence", "verify this from company records"],
    ["abstained", "not_verified", "verify this from company records"],
    ["abstained", "restricted_only", "documents are restricted"],
    ["unavailable", "not_configured", "not set up"],
    ["unavailable", "provider", "temporarily unavailable"],
  ] as const)("explains %s: %s without showing sources", (status, reason, text) => {
    const html = render({ ...unmade, status, reason, claims: [], sources: [] });
    expect(html).toContain(text);
    expect(html).not.toContain('aria-label="Sources"');
    expect(html).toContain('href="/search"');
  });

  it("says which model wrote the answer, and why a stronger one", () => {
    const standard = render({ ...answered, model: "small-model", route: "standard" });
    expect(standard).toContain("Written by small-model");
    expect(standard).not.toContain("stronger model");
    const strong = render({
      ...answered,
      model: "big-model",
      route: "strong",
      route_reason: "comparison across documents",
    });
    expect(strong).toContain("Written by big-model, a stronger model: comparison across documents");
  });

  it("says when a stored answer was reused", () => {
    expect(render({ ...answered, cached: true })).toContain("Reused a verified answer");
    expect(render(answered)).not.toMatch(/Written by|Reused/);
  });

  const noDocuments = { ...unmade, reason: null, claims: [], sources: [] };

  it("shows records as plain text, marked as read without a model", () => {
    const html = render({
      ...noDocuments,
      status: "answered",
      tool: "get_ticket_status",
      lines: ["TKT-10001, <b>Broken</b> chair: open"],
    });
    expect(html).toContain("From company records");
    expect(html).toContain("&lt;b&gt;Broken&lt;/b&gt; chair");
    expect(html).not.toContain('aria-label="Sources"');
  });

  it.each([
    ["denied", "other_persons_record", "someone else", []],
    ["denied", "not_allowed", "Your role cannot do that", []],
    ["abstained", "needs_details", "Give dates", ["Give dates"]],
    ["abstained", "record_problem", "You have no order", ["You have no order ORD-1"]],
  ] as const)("explains %s: %s without offering Search", (status, reason, text, lines) => {
    const html = render({ ...noDocuments, status, reason, lines: [...lines] });
    expect(html).toContain(text);
    expect(html).not.toContain('href="/search"');
  });

  it("asks for confirmation with two protected forms", () => {
    const html = render({
      ...noDocuments,
      status: "confirmation_required",
      tool: "create_support_ticket",
      action: {
        id: "10000000-0000-0000-0000-000000000001",
        tool: "create_support_ticket",
        summary: "Create a support ticket: Broken badge",
        expires_at: "2026-11-26T10:00:00Z",
      },
    });
    expect(html).toContain("Create a support ticket: Broken badge");
    expect(html).toContain("Nothing happens until you confirm");
    for (const intent of ["action.confirm", "action.cancel"]) {
      expect(html).toContain(`name="intent" value="${intent}"`);
    }
    expect(html.match(/value="token-1"/g)).toHaveLength(2);
  });

  it("starts with an empty question box", () => {
    const html = renderToStaticMarkup(<AskView csrfToken="t" access={access} />);
    expect(html).toContain("Your question");
    expect(html).not.toContain("<mark");
  });
});

describe("search results", () => {
  it("numbers passages without showing raw scores", () => {
    const html = renderToStaticMarkup(<SearchResults query="hours" passages={[passage]} />);
    expect(html).toContain("Office timings");
    expect(html).not.toContain("0.9");
  });

  it("says when there are none", () => {
    const html = renderToStaticMarkup(<SearchResults query="x" passages={[]} />);
    expect(html).toContain("Nothing found");
  });
});
