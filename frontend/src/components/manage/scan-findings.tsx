import { Badge, type BadgeVariant } from "@/components/reui/badge";
import type { ScanReport } from "@/lib/api";
import { label } from "@/lib/roles";

const REASONS: Record<string, string> = {
  classifier: "Looks like a prompt injection",
  override: "Tries to override instructions",
  reveal_prompt: "Asks to reveal instructions",
  persona: "Tries to change the assistant's role",
  jailbreak: "Jailbreak wording",
  fake_authority: "Poses as a system message",
  permission_claim: "Claims new permissions",
  addresses_assistant: "Gives the assistant orders",
  steers_answers: "Dictates an answer",
  hides_from_reader: "Asks to hide something",
};

function trustBadge(trust: number): BadgeVariant {
  if (trust >= 80) return "success-light";
  return trust >= 50 ? "warning-light" : "destructive-light";
}

/** What the file scan found, for the person deciding whether to approve. */
export function ScanFindings({ report }: { report: ScanReport | null }) {
  if (!report || report.trust === null) {
    return (
      <p className="text-sm text-warning-foreground">
        This file was not checked for planted content
      </p>
    );
  }
  const personal = Object.entries(report.personal_data);
  return (
    <div className="flex flex-col gap-2 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={trustBadge(report.trust)}>Trust score {report.trust} of 100</Badge>
        {report.warnings.length === 0 && <span>No warning signs found</span>}
      </div>
      {report.warnings.length > 0 && (
        <ul className="list-disc pl-5">
          {report.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
      {report.flagged.length > 0 && (
        <details>
          <summary className="cursor-pointer font-medium">Show flagged passages</summary>
          <ul className="mt-2 flex flex-col gap-3">
            {report.flagged.map((flag) => (
              <li key={flag.passage} className="flex flex-col gap-1">
                <span className="text-xs text-muted-foreground">
                  Passage {flag.passage}
                  {flag.page !== null && `, page ${flag.page}`}:{" "}
                  {flag.reasons.map((reason) => REASONS[reason] ?? reason).join(", ")}
                </span>
                <blockquote className="rounded-md border bg-muted/40 p-2 font-mono text-xs break-words whitespace-pre-wrap">
                  {flag.excerpt}
                </blockquote>
              </li>
            ))}
          </ul>
        </details>
      )}
      {personal.length > 0 && (
        <p className="text-muted-foreground">
          Personal data found:{" "}
          {personal
            .map(([kind, count]) => `${label(kind.toLowerCase().replaceAll("_", " "))} ${count}`)
            .join(", ")}
        </p>
      )}
      <p className="text-muted-foreground">
        False statements are not detected. Check the file&apos;s facts before you approve it
      </p>
    </div>
  );
}
