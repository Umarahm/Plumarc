import { Tick02Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { AutoRefresh } from "@/components/auto-refresh";
import { ActionForm, SubmitButton } from "@/components/forms/action-form";
import { FormDialog } from "@/components/forms/form-dialog";
import { DocumentFields } from "@/components/manage/fields";
import { ScanFindings } from "@/components/manage/scan-findings";
import { PageHeader } from "@/components/page-header";
import { Panel } from "@/components/panel";
import { Alert, AlertDescription } from "@/components/reui/alert";
import { Badge } from "@/components/reui/badge";
import { Input } from "@/components/ui/input";
import type { Account, DocumentDetail, Version } from "@/lib/api";
import {
  CLASSIFICATION_BADGE,
  IN_PROGRESS,
  label,
  VERSION_STATUS,
  type VersionStatus,
} from "@/lib/roles";
import { ACCEPTED_FILES } from "@/lib/upload";
import { cn } from "@/lib/utils";

type Props = {
  orgId: string;
  document: DocumentDetail;
  account: Pick<Account, "user_id" | "platform_admin">;
  csrfToken: string;
};

export function DocumentView({ orgId, document, account, csrfToken }: Props) {
  const ids = { org_id: orgId, document_id: document.id };
  const crumbs = [
    ...(account.platform_admin ? [{ href: "/manage", label: "Organizations" }] : []),
    { href: `/manage/${orgId}`, label: document.organization },
  ];

  return (
    <>
      <PageHeader title={document.title} crumbs={crumbs}>
        <Badge variant={CLASSIFICATION_BADGE[document.classification]}>
          {label(document.classification)}
        </Badge>
      </PageHeader>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Panel
          title="Files"
          description="A file becomes searchable after another admin approves it"
          className="flex flex-col gap-4"
        >
          <ActionForm
            action="/api/upload"
            encType="multipart/form-data"
            csrfToken={csrfToken}
            ids={ids}
            reset
            className="flex flex-wrap items-end gap-3"
          >
            <label className="flex min-w-0 flex-1 basis-60 flex-col gap-2 text-sm">
              PDF, Word, text or Markdown, up to 10 MB
              <Input type="file" name="file" accept={ACCEPTED_FILES} required />
            </label>
            <SubmitButton loadingText="Uploading" successText="Uploaded">
              Upload
            </SubmitButton>
          </ActionForm>

          {document.versions.some((version) => IN_PROGRESS.includes(version.status)) && (
            <AutoRefresh />
          )}

          {document.versions.length === 0 ? (
            <p className="border-t pt-4 text-sm text-muted-foreground">No files yet</p>
          ) : (
            <ol className="divide-y border-t">
              {document.versions.map((version) => (
                <li key={version.id} className="flex flex-col gap-3 py-4 last:pb-0">
                  <VersionRow version={version} />
                  {IN_PROGRESS.includes(version.status) && (
                    <ActionForm
                      csrfToken={csrfToken}
                      intent="version.retry"
                      ids={{ ...ids, version_id: version.id }}
                      className="flex flex-wrap items-center gap-3"
                    >
                      <span className="text-sm text-muted-foreground">Stuck here?</span>
                      <SubmitButton
                        variant="outline"
                        size="sm"
                        loadingText="Queuing"
                        successText="Queued"
                      >
                        Try again
                      </SubmitButton>
                    </ActionForm>
                  )}
                  {version.status === "pending_approval" && (
                    <>
                      <ScanFindings report={version.scan_report} />
                      {version.uploader_id === account.user_id ? (
                        <Alert variant="warning">
                          <AlertDescription className="col-span-2 col-start-1">
                            Another admin has to review a file you uploaded
                          </AlertDescription>
                        </Alert>
                      ) : (
                        <Review
                          ids={{ ...ids, version_id: version.id }}
                          csrfToken={csrfToken}
                          // A missing report counts as a finding.
                          confirm={version.scan_report?.needs_review ?? true}
                        />
                      )}
                    </>
                  )}
                  <Lifecycle
                    status={version.status}
                    ids={{ ...ids, version_id: version.id }}
                    csrfToken={csrfToken}
                  />
                </li>
              ))}
            </ol>
          )}
        </Panel>

        <div className="flex flex-col gap-6">
          <Panel title="Details and access">
            <ActionForm
              // Remount after a save so the fields show what is stored.
              key={`${document.title}-${document.classification}-${document.roles.join()}`}
              csrfToken={csrfToken}
              intent="document.update"
              ids={ids}
              className="flex flex-col gap-4 text-sm"
            >
              <DocumentFields document={document} />
              <SubmitButton variant="outline" className="self-start">
                Save document
              </SubmitButton>
            </ActionForm>
          </Panel>

          <div>
            <FormDialog
              trigger="Delete document"
              variant="destructive"
              title={`Delete ${document.title}`}
              description="Removes the document, every file version and its search entries"
            >
              <ActionForm
                csrfToken={csrfToken}
                intent="document.delete"
                ids={ids}
                className="flex flex-col gap-4"
              >
                <SubmitButton
                  variant="destructive"
                  className="self-end"
                  loadingText="Deleting"
                  successText="Deleted"
                >
                  Delete permanently
                </SubmitButton>
              </ActionForm>
            </FormDialog>
          </div>
        </div>
      </div>
    </>
  );
}

function size(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  return kb < 1024 ? `${kb.toFixed(1)} KB` : `${(kb / 1024).toFixed(1)} MB`;
}

const STEPS = ["Uploaded", "Scanned", "Approved", "Searchable"];

/** How many steps each state has completed. Ended states show no progress bar. */
const REACHED: Partial<Record<VersionStatus, number>> = {
  uploaded: 1,
  scanning: 1,
  pending_approval: 2,
  approved: 3,
  indexing: 3,
  published: 4,
};

function Steps({ status }: { status: VersionStatus }) {
  const reached = REACHED[status];
  if (!reached) return null;
  return (
    <ol aria-label="Progress" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
      {STEPS.map((step, index) => {
        const done = index < reached;
        return (
          <li
            key={step}
            aria-current={index === reached - 1 ? "step" : undefined}
            className={cn("flex items-center gap-1", !done && "text-muted-foreground")}
          >
            <span
              className={cn(
                "grid size-4 place-items-center rounded-full border",
                done && "border-success text-success",
              )}
            >
              {done && <HugeiconsIcon icon={Tick02Icon} strokeWidth={2} className="size-3" />}
            </span>
            {step}
            <span className="sr-only">{done ? "(done)" : "(not yet)"}</span>
          </li>
        );
      })}
    </ol>
  );
}

function VersionRow({ version }: { version: Version }) {
  const status = VERSION_STATUS[version.status];
  const report = version.scan_report;
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-mono text-xs text-muted-foreground">v{version.version}</span>
        <span className="font-medium break-all">{version.filename}</span>
        <Badge variant={status.badge}>{status.text}</Badge>
      </div>
      <p className="text-xs text-muted-foreground tabular-nums">
        {size(version.size_bytes)}, uploaded {version.created_at.slice(0, 10)} by{" "}
        {version.uploaded_by ?? "someone outside this organization"}
        {version.approved_by &&
          `, ${version.status === "rejected" ? "rejected" : "approved"} by ${version.approved_by}`}
        {report &&
          `. Found ${report.pages} ${report.pages === 1 ? "page" : "pages"} and ${report.passages} ${report.passages === 1 ? "passage" : "passages"}`}
      </p>
      <p className="truncate font-mono text-xs text-muted-foreground" title={version.sha256}>
        sha256 {version.sha256}
      </p>
      <Steps status={version.status} />
      {version.error && (
        <Alert variant="destructive">
          <AlertDescription className="col-span-2 col-start-1">{version.error}</AlertDescription>
        </Alert>
      )}
    </>
  );
}

type ActionProps = { ids: Record<string, string>; csrfToken: string };

const WITHDRAWABLE: VersionStatus[] = ["approved", "indexing", "published", "superseded"];

/** Taking a published file down, and bringing an earlier one back. */
function Lifecycle({ status, ids, csrfToken }: ActionProps & { status: VersionStatus }) {
  if (status === "withdrawn") {
    return (
      <ActionForm
        csrfToken={csrfToken}
        intent="version.restore"
        ids={ids}
        className="flex flex-wrap gap-2"
      >
        <SubmitButton variant="outline" size="sm" loadingText="Sending" successText="Sent">
          Send back for review
        </SubmitButton>
      </ActionForm>
    );
  }
  if (!WITHDRAWABLE.includes(status)) return null;
  return (
    <div className="flex flex-wrap gap-2">
      {status === "superseded" && (
        <FormDialog
          trigger="Roll back to this version"
          variant="outline"
          title="Roll back to this version"
          description="Newer versions are withdrawn at once. This one is searchable again after it is indexed"
        >
          <ActionForm
            csrfToken={csrfToken}
            intent="version.restore"
            ids={ids}
            className="flex flex-col gap-4"
          >
            <SubmitButton className="self-end" loadingText="Rolling back" successText="Done">
              Roll back
            </SubmitButton>
          </ActionForm>
        </FormDialog>
      )}
      <FormDialog
        trigger="Withdraw"
        variant="destructive"
        title="Withdraw this version"
        description="It leaves Search and Ask at once, and returns only after another review"
      >
        <ActionForm
          csrfToken={csrfToken}
          intent="version.withdraw"
          ids={ids}
          className="flex flex-col gap-4"
        >
          <SubmitButton
            variant="destructive"
            className="self-end"
            loadingText="Withdrawing"
            successText="Withdrawn"
          >
            Withdraw version
          </SubmitButton>
        </ActionForm>
      </FormDialog>
    </div>
  );
}

function Review({ ids, csrfToken, confirm }: ActionProps & { confirm: boolean }) {
  return (
    <div className="flex flex-wrap items-start gap-2">
      <ActionForm
        csrfToken={csrfToken}
        intent="version.decide"
        ids={{ ...ids, decision: "approve" }}
        className={cn("flex flex-wrap items-center gap-2", confirm && "basis-full")}
      >
        {confirm && (
          <label className="flex basis-full items-center gap-2 text-sm">
            <input type="checkbox" name="accept_findings" value="yes" required />I have read the
            findings and still want to publish this file
          </label>
        )}
        <SubmitButton loadingText="Approving" successText="Approved">
          Approve
        </SubmitButton>
      </ActionForm>
      <ActionForm
        csrfToken={csrfToken}
        intent="version.decide"
        ids={{ ...ids, decision: "reject" }}
        className="flex flex-wrap gap-2"
      >
        <SubmitButton variant="outline" loadingText="Rejecting" successText="Rejected">
          Reject
        </SubmitButton>
      </ActionForm>
    </div>
  );
}
