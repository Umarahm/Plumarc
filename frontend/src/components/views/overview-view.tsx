import Link from "next/link";
import { AccessTag } from "@/components/access-tag";
import { CopyButton } from "@/components/copy-button";
import { FilterTable } from "@/components/filter-table";
import { Notice } from "@/components/notice";
import { PageHeader } from "@/components/page-header";
import { Panel } from "@/components/panel";
import { Badge } from "@/components/reui/badge";
import { buttonVariants } from "@/components/ui/button";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import type { Account, CompanyDocument } from "@/lib/api";
import { CLASSIFICATION_BADGE, label } from "@/lib/roles";

export function OverviewView({
  account,
  documents,
}: {
  account: Account;
  documents: CompanyDocument[];
}) {
  if (!account.membership) {
    return (
      <Notice
        title="No organization yet"
        text={
          account.platform_admin
            ? "You are the platform admin. Add yourself to an organization to open its documents"
            : "Ask an administrator to add this user ID to an organization"
        }
      >
        <div className="flex max-w-full flex-wrap items-center gap-2">
          <code className="rounded-md border bg-card px-3 py-2 font-mono text-sm break-all">
            {account.sub}
          </code>
          <CopyButton value={account.sub}>Copy ID</CopyButton>
        </div>
        {account.platform_admin && (
          <Link href="/manage" className={buttonVariants()}>
            Manage organizations
          </Link>
        )}
      </Notice>
    );
  }

  const searchable = documents.filter((document) => document.searchable).length;
  return (
    <>
      <PageHeader
        title="Overview"
        actions={
          <Link href="/ask" className={buttonVariants()}>
            Ask a question
          </Link>
        }
      />

      <Panel title="Your access" description="Decided by your role in the database">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <AccessTag
            role={account.membership.role}
            organization={account.membership.org_name}
          />
          <dl className="flex gap-10">
            <Figure label="Documents you can open" value={documents.length} />
            <Figure label="Searchable now" value={searchable} />
          </dl>
        </div>
      </Panel>

      <Panel title="Documents you can open" flush>
        <FilterTable
          name="documents"
          columns={3}
          empty="No documents are shared with your role"
          actions={
            <Link href="/search" className={buttonVariants({ variant: "outline" })}>
              Search their contents
            </Link>
          }
          head={
            <TableRow>
              <TableHead>Document</TableHead>
              <TableHead>Classification</TableHead>
              <TableHead>Search</TableHead>
            </TableRow>
          }
          rows={documents.map((document) => ({
            key: document.id,
            text: `${document.title} ${document.classification}`,
            row: (
              <>
                <TableCell className="font-medium">{document.title}</TableCell>
                <TableCell>
                  <Badge variant={CLASSIFICATION_BADGE[document.classification]}>
                    {label(document.classification)}
                  </Badge>
                </TableCell>
                <TableCell className="text-muted-foreground">
                  {document.searchable ? "Searchable" : "No published file"}
                </TableCell>
              </>
            ),
          }))}
        />
      </Panel>
    </>
  );
}

function Figure({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex flex-col-reverse">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-3xl font-semibold tabular-nums">{value}</dd>
    </div>
  );
}
