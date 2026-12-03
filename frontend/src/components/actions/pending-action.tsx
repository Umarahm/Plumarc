"use client";

import { useState } from "react";
import { ActionForm, SubmitButton } from "@/components/forms/action-form";
import { Alert, AlertDescription, AlertTitle } from "@/components/reui/alert";
import type { PendingAction } from "@/lib/api";

/** A change that happens only when the person confirms it here. */
export function PendingActionCard({
  action,
  csrfToken,
}: {
  action: PendingAction;
  csrfToken: string;
}) {
  const [outcome, setOutcome] = useState<"Done" | "Cancelled" | null>(null);
  const ids = { action_id: action.id };

  return (
    <Alert variant={outcome ? "success" : "info"}>
      <AlertTitle className="line-clamp-none break-words">{action.summary}</AlertTitle>
      <AlertDescription className="gap-3">
        {outcome ? (
          <p>{outcome}</p>
        ) : (
          <>
            <p>Nothing happens until you confirm. This offer lasts 15 minutes</p>
            <div className="flex flex-wrap items-start gap-2">
              <ActionForm
                csrfToken={csrfToken}
                intent="action.confirm"
                ids={ids}
                onDone={() => setOutcome("Done")}
                className="flex flex-wrap gap-2"
              >
                <SubmitButton size="sm" loadingText="Confirming" successText="Done">
                  Confirm
                </SubmitButton>
              </ActionForm>
              <ActionForm
                csrfToken={csrfToken}
                intent="action.cancel"
                ids={ids}
                onDone={() => setOutcome("Cancelled")}
                className="flex flex-wrap gap-2"
              >
                <SubmitButton
                  variant="outline"
                  size="sm"
                  className="bg-card text-foreground"
                  loadingText="Cancelling"
                  successText="Cancelled"
                >
                  Cancel
                </SubmitButton>
              </ActionForm>
            </div>
          </>
        )}
      </AlertDescription>
    </Alert>
  );
}
