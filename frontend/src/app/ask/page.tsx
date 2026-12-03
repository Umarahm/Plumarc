import { PendingActionCard } from "@/components/actions/pending-action";
import { ProblemNotice } from "@/components/notice";
import { PageHeader } from "@/components/page-header";
import { AppPage } from "@/components/shell/app-page";
import { AskView } from "@/components/views/ask-view";
import { load, type PendingAction } from "@/lib/api";

export default function Ask() {
  return (
    <AppPage<PendingAction[]>
      active="ask"
      fetch={async (account) => {
        if (!account.membership) return { status: "ok", data: [] };
        const waiting = await load<PendingAction[]>("/v1/actions");
        // The list is an extra: asking still works when it cannot be read.
        return { status: "ok", data: waiting.status === "ok" ? waiting.data : [] };
      }}
      render={(waiting, { account, csrfToken }) =>
        account.membership && account.actions.includes("documents:list") ? (
          <>
            <PageHeader
              title="Ask"
              description="Answers come from documents and records your role can open"
            />
            <AskView csrfToken={csrfToken} access={account.membership} />
            {waiting.length > 0 && (
              <section aria-label="Waiting for your confirmation" className="flex flex-col gap-3">
                <h2 className="text-sm font-medium">Waiting for your confirmation</h2>
                {waiting.map((action) => (
                  <PendingActionCard key={action.id} action={action} csrfToken={csrfToken} />
                ))}
              </section>
            )}
          </>
        ) : (
          <ProblemNotice problem="forbidden" />
        )
      }
    />
  );
}
