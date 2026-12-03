"use client";

import Link from "next/link";
import { useId, useState } from "react";
import { AccessTag } from "@/components/access-tag";
import { PendingActionCard } from "@/components/actions/pending-action";
import { Panel } from "@/components/panel";
import { QueryForm } from "@/components/query/query-form";
import { useQuery } from "@/components/query/use-query";
import { Alert, AlertDescription, AlertTitle } from "@/components/reui/alert";
import { SourceCard } from "@/components/source-card";
import { buttonVariants } from "@/components/ui/button";
import type { Account, Answer } from "@/lib/api";
import { cn } from "@/lib/utils";

type Access = NonNullable<Account["membership"]>;

export function AskView({ csrfToken, access }: { csrfToken: string; access: Access }) {
  const ask = useQuery<Answer>("/api/ask", csrfToken);

  return (
    <div className="flex flex-col gap-4">
      <QueryForm
        query={ask}
        label="Your question"
        placeholder="When does the office open?"
        action="Ask"
        busy="Reading the documents your role can open"
      />
      <div aria-live="polite">
        {ask.result && (
          // A new answer starts with no source selected.
          <AnswerResult
            key={ask.result.query}
            answer={ask.result.data}
            access={access}
            csrfToken={csrfToken}
          />
        )}
      </div>
    </div>
  );
}

const UNVERIFIED = "I couldn't verify this from company records";

const REASONS: Record<NonNullable<Answer["reason"]>, { title: string; text: string }> = {
  no_evidence: {
    title: UNVERIFIED,
    text: "Nothing your role can open seems to cover this question",
  },
  not_verified: {
    title: UNVERIFIED,
    text: "The documents did not support a clear answer",
  },
  restricted_only: {
    title: "The matching documents are restricted",
    text: "Restricted text is not sent to the model. Search shows it to you directly",
  },
  not_configured: {
    title: "Written answers are not set up",
    text: "An administrator needs to add a model key. Search still works",
  },
  provider: {
    title: "Written answers are temporarily unavailable",
    text: "No model is responding. Try again in a minute, or use Search",
  },
  other_persons_record: {
    title: "That is someone else's record",
    text: "Other people's personal records are not shown",
  },
  not_allowed: {
    title: "Your role cannot do that",
    text: "Ask an administrator if you need access",
  },
  needs_details: { title: "A little more is needed", text: "" },
  record_problem: { title: "That did not work", text: "" },
};

// Nothing in the documents would help with these.
const NOT_ABOUT_DOCUMENTS = [
  "other_persons_record",
  "not_allowed",
  "needs_details",
  "record_problem",
];

function origin(answer: Answer): string | null {
  if (answer.cached) return "Reused a verified answer to the same question";
  if (!answer.model) return null;
  const why = answer.route === "strong" ? `, a stronger model: ${answer.route_reason}` : "";
  return `Written by ${answer.model}${why}`;
}

export function AnswerResult({
  answer,
  access,
  csrfToken,
}: {
  answer: Answer;
  access: Access;
  csrfToken: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const id = useId();

  if (answer.action) {
    return <PendingActionCard action={answer.action} csrfToken={csrfToken} />;
  }

  if (answer.status !== "answered") {
    const reason = answer.reason ?? "not_verified";
    const { title, text } = REASONS[reason];
    return (
      <Alert variant="warning">
        <AlertTitle className="line-clamp-none">{title}</AlertTitle>
        <AlertDescription className="gap-3">
          {(text ? [text] : answer.lines).map((line) => (
            <p key={line}>{line}</p>
          ))}
          {!NOT_ABOUT_DOCUMENTS.includes(reason) && (
            <Link
              href="/search"
              // The alert mutes its text; the button must not look disabled.
              className={buttonVariants({ variant: "outline", size: "sm", className: "bg-card text-foreground" })}
            >
              Open Search
            </Link>
          )}
        </AlertDescription>
      </Alert>
    );
  }

  if (answer.tool) {
    return (
      <Panel title="From company records" description="Read directly, without a language model">
        <div className="flex flex-col gap-4">
          <ul className="flex flex-col gap-2 break-words">
            {answer.lines.map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-2 border-t pt-4 text-xs text-muted-foreground">
            Limited to what this access can see
            <AccessTag role={access.role} organization={access.org_name} />
          </div>
        </div>
      </Panel>
    );
  }

  function show(source: number) {
    setActive(source);
    document.getElementById(`${id}-${source}`)?.scrollIntoView({ block: "nearest" });
  }

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <Panel title="Answer" description="Every sentence quotes a source you can open">
        <div className="flex flex-col gap-4">
          <p className="leading-7">
            {answer.claims.map((claim, index) => (
              <span key={index}>
                {claim.text}
                <button
                  type="button"
                  onClick={() => show(claim.source)}
                  aria-pressed={active === claim.source}
                  aria-label={`Show source ${claim.source}`}
                  className={cn(
                    "mx-1 inline-grid size-5 cursor-pointer place-items-center rounded-sm border align-text-top font-mono text-xs text-primary tabular-nums transition-colors hover:bg-muted",
                    active === claim.source &&
                      "border-primary bg-primary text-primary-foreground hover:bg-primary",
                  )}
                >
                  {claim.source}
                </button>{" "}
              </span>
            ))}
          </p>
          <div className="flex flex-wrap items-center gap-2 border-t pt-4 text-xs text-muted-foreground">
            Answered from what this access can open
            <AccessTag role={access.role} organization={access.org_name} />
          </div>
          {origin(answer) && (
            <p className="text-xs break-words text-muted-foreground">{origin(answer)}</p>
          )}
        </div>
      </Panel>

      <section aria-label="Sources" className="flex flex-col gap-3">
        <h2 className="text-sm font-medium">Sources</h2>
        <ol className="flex flex-col gap-3">
          {answer.sources.map((passage, index) => (
            <li key={passage.chunk_id}>
              <SourceCard
                id={`${id}-${index + 1}`}
                passage={passage}
                number={index + 1}
                active={active === index + 1}
                quotes={answer.claims
                  .filter((claim) => claim.source === index + 1)
                  .map((claim) => claim.quote)}
              />
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
