import Link from "next/link";
import { AccessMatrix } from "@/components/access-matrix";
import { CopyButton } from "@/components/copy-button";
import { FilterTable } from "@/components/filter-table";
import { ActionForm, SubmitButton } from "@/components/forms/action-form";
import { FormDialog } from "@/components/forms/form-dialog";
import { DocumentFields, RoleSelect } from "@/components/manage/fields";
import { PageHeader } from "@/components/page-header";
import { Panel } from "@/components/panel";
import { Badge } from "@/components/reui/badge";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import type { Account, ManagedDocument, Member, OrganizationDetail } from "@/lib/api";
import { CLASSIFICATION_BADGE, label, VERSION_STATUS } from "@/lib/roles";
import { cn } from "@/lib/utils";

export const TABS = ["documents", "people", "access", "settings"] as const;
export type Tab = (typeof TABS)[number];

const TAB_LABELS: Record<Tab, string> = {
  documents: "Documents",
  people: "People",
  access: "Access matrix",
  settings: "Settings",
};

type Viewer = Pick<Account, "user_id" | "platform_admin">;

type Props = {
  organization: OrganizationDetail;
  account: Viewer;
  csrfToken: string;
  tab?: unknown;
};

export function OrganizationView({ organization, account, csrfToken, tab }: Props) {
  const tabs = TABS.filter((name) => name !== "settings" || account.platform_admin);
  const current = tabs.find((name) => name === tab) ?? "documents";
  const base = `/manage/${organization.id}`;

  return (
    <>
      <PageHeader
        title={organization.name}
        crumbs={account.platform_admin ? [{ href: "/manage", label: "Organizations" }] : []}
      />
      <nav aria-label="Organization" className="flex gap-1 overflow-x-auto border-b">
        {tabs.map((name) => (
          <Link
            key={name}
            href={`${base}?tab=${name}`}
            aria-current={name === current ? "page" : undefined}
            className={cn(
              "-mb-px border-b-2 border-transparent px-2 py-2 sm:px-3 text-sm whitespace-nowrap text-muted-foreground transition-colors hover:text-foreground",
              name === current && "border-brand font-medium text-foreground",
            )}
          >
            {TAB_LABELS[name]}
          </Link>
        ))}
      </nav>

      {current === "documents" && (
        <Documents organization={organization} csrfToken={csrfToken} />
      )}
      {current === "people" && (
        <People organization={organization} account={account} csrfToken={csrfToken} />
      )}
      {current === "access" && <Access organization={organization} />}
      {current === "settings" && (
        <Settings organization={organization} csrfToken={csrfToken} />
      )}
    </>
  );
}

export function DocumentStatus({ document }: { document: ManagedDocument }) {
  if (!document.latest_status) {
    return <span className="text-muted-foreground">No file yet</span>;
  }
  const status = VERSION_STATUS[document.latest_status];
  const older =
    document.published_version !== null &&
    document.published_version !== document.latest_version;
  return (
    <span className="inline-flex items-center gap-2">
      <Badge variant={status.badge}>{status.text}</Badge>
      {older && (
        <span className="text-xs text-muted-foreground">
          v{document.published_version} searchable
        </span>
      )}
    </span>
  );
}

export function NewDocumentForm({ orgId, csrfToken }: { orgId: string; csrfToken: string }) {
  return (
    <ActionForm
      csrfToken={csrfToken}
      intent="document.create"
      ids={{ org_id: orgId }}
      reset
      className="flex flex-col gap-4"
    >
      <DocumentFields />
      <SubmitButton className="self-end" loadingText="Adding" successText="Added">
        Add document
      </SubmitButton>
    </ActionForm>
  );
}

function Documents({
  organization,
  csrfToken,
}: Pick<Props, "organization" | "csrfToken">) {
  return (
    <Panel title="Documents" description="Open a document to add files and review them" flush>
      <FilterTable
        name="documents"
        columns={4}
        empty="No documents yet"
        actions={
          <FormDialog trigger="New document" title="New document" add>
            <NewDocumentForm orgId={organization.id} csrfToken={csrfToken} />
          </FormDialog>
        }
        head={
          <TableRow>
            <TableHead>Document</TableHead>
            <TableHead className="hidden sm:table-cell">Classification</TableHead>
            <TableHead className="hidden lg:table-cell">Who can open it</TableHead>
            <TableHead>File</TableHead>
          </TableRow>
        }
        rows={organization.documents.map((document) => {
          const roles = document.roles.map(label).join(", ");
          return {
            key: document.id,
            text: `${document.title} ${document.classification} ${roles}`,
            row: (
              <>
                <TableCell>
                  <Link
                    href={`/manage/${organization.id}/documents/${document.id}`}
                    className="font-medium text-primary underline-offset-4 hover:underline"
                  >
                    {document.title}
                  </Link>
                </TableCell>
                <TableCell className="hidden sm:table-cell">
                  <Badge variant={CLASSIFICATION_BADGE[document.classification]}>
                    {label(document.classification)}
                  </Badge>
                </TableCell>
                <TableCell className="hidden text-muted-foreground lg:table-cell">
                  {roles || "Nobody"}
                </TableCell>
                <TableCell>
                  <DocumentStatus document={document} />
                </TableCell>
              </>
            ),
          };
        })}
      />
    </Panel>
  );
}

export function AddPersonForm({ orgId, csrfToken }: { orgId: string; csrfToken: string }) {
  return (
    <ActionForm
      csrfToken={csrfToken}
      intent="member.add"
      ids={{ org_id: orgId }}
      reset
      className="flex flex-col gap-4"
    >
      <label className="flex flex-col gap-2">
        User ID
        <Input name="user_sub" required maxLength={255} autoComplete="off" />
      </label>
      <label className="flex flex-col gap-2">
        Name
        <Input name="display_name" required maxLength={200} autoComplete="off" />
      </label>
      <label className="flex flex-col gap-2">
        Role
        <RoleSelect />
      </label>
      <SubmitButton className="self-end" loadingText="Adding" successText="Added">
        Add person
      </SubmitButton>
    </ActionForm>
  );
}

/** Who a person reports to. A manager sees their reports' attendance. */
function ManagerForm({
  ids,
  member,
  managers,
  csrfToken,
}: {
  ids: Record<string, string>;
  member: Member;
  managers: Member[];
  csrfToken: string;
}) {
  const choices = managers.filter((manager) => manager.user_id !== member.user_id);
  if (member.role === "customer" || choices.length === 0) return null;
  return (
    <ActionForm
      // Remount after a save so the field shows what is stored.
      key={member.manager_id}
      csrfToken={csrfToken}
      intent="member.manager"
      ids={ids}
      className="flex flex-wrap items-center justify-end gap-2"
    >
      <label className="w-32 sm:w-36">
        <span className="sr-only">Manager of {member.display_name}</span>
        <NativeSelect name="manager_id" defaultValue={member.manager_id ?? ""} className="w-full">
          <NativeSelectOption value="">No manager</NativeSelectOption>
          {choices.map((manager) => (
            <NativeSelectOption key={manager.user_id} value={manager.user_id}>
              {manager.display_name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </label>
      <SubmitButton variant="outline" className="w-32">
        Save manager
      </SubmitButton>
    </ActionForm>
  );
}

export function MemberControls({
  orgId,
  member,
  managers = [],
  csrfToken,
}: {
  orgId: string;
  member: Member;
  managers?: Member[];
  csrfToken: string;
}) {
  const ids = { org_id: orgId, user_id: member.user_id };
  return (
    <div className="flex flex-col items-end gap-2 sm:flex-row sm:items-start sm:justify-end">
      <div className="flex flex-col items-end gap-2">
        <ActionForm
          csrfToken={csrfToken}
          intent="member.role"
          ids={ids}
          className="flex flex-wrap items-center justify-end gap-2"
        >
          <label className="w-32 sm:w-36">
            <span className="sr-only">Role of {member.display_name}</span>
            <RoleSelect value={member.role} />
          </label>
          <SubmitButton variant="outline" className="w-32">
            Save role
          </SubmitButton>
        </ActionForm>
        <ManagerForm ids={ids} member={member} managers={managers} csrfToken={csrfToken} />
      </div>
      <FormDialog
        trigger="Remove"
        variant="ghost"
        title={`Remove ${member.display_name}`}
        description="They lose access to this organization's documents"
      >
        <ActionForm
          csrfToken={csrfToken}
          intent="member.remove"
          ids={ids}
          className="flex flex-col gap-4"
        >
          <SubmitButton
            variant="destructive"
            className="self-end"
            loadingText="Removing"
            successText="Removed"
          >
            Remove person
          </SubmitButton>
        </ActionForm>
      </FormDialog>
    </div>
  );
}

function People({
  organization,
  account,
  csrfToken,
}: Pick<Props, "organization" | "account" | "csrfToken">) {
  return (
    <Panel title="People" description="A role decides which documents and tools a person can use" flush>
      <FilterTable
        name="people"
        columns={3}
        empty="Nobody belongs to this organization yet"
        actions={
          <FormDialog
            trigger="Add person"
            title="Add person"
            description="They sign in once and send you the user ID shown on their home page"
            add
          >
            <AddPersonForm orgId={organization.id} csrfToken={csrfToken} />
          </FormDialog>
        }
        head={
          <TableRow>
            <TableHead>Person</TableHead>
            <TableHead className="hidden lg:table-cell">User ID</TableHead>
            <TableHead className="text-right">Role</TableHead>
          </TableRow>
        }
        rows={organization.members.map((member) => {
          const isSelf = member.user_id === account.user_id;
          return {
            key: member.user_id,
            text: `${member.display_name} ${member.user_sub} ${member.role}`,
            row: (
              <>
                <TableCell className="font-medium whitespace-normal">
                  {member.display_name}
                  {isSelf && <span className="text-muted-foreground"> (you)</span>}
                  <code className="block font-mono text-xs font-normal break-all text-muted-foreground lg:hidden">
                    {member.user_sub}
                  </code>
                </TableCell>
                <TableCell className="hidden lg:table-cell">
                  <span className="inline-flex items-center gap-2">
                    <code className="font-mono text-xs text-muted-foreground">
                      {member.user_sub}
                    </code>
                    <CopyButton value={member.user_sub} />
                  </span>
                </TableCell>
                <TableCell className="text-right">
                  {isSelf && !account.platform_admin ? (
                    <Badge>{label(member.role)}</Badge>
                  ) : (
                    <MemberControls
                      orgId={organization.id}
                      member={member}
                      managers={organization.members.filter((other) => other.role === "manager")}
                      csrfToken={csrfToken}
                    />
                  )}
                </TableCell>
              </>
            ),
          };
        })}
      />
    </Panel>
  );
}

function Access({ organization }: Pick<Props, "organization">) {
  return (
    <Panel
      title="Access matrix"
      description="Which roles can open each document. Open a document to change it"
      flush
    >
      {organization.documents.length === 0 ? (
        <p className="p-4 text-sm text-muted-foreground">No documents yet</p>
      ) : (
        <AccessMatrix
          caption={`Which roles can open each document in ${organization.name}`}
          rows={organization.documents.map((document) => ({
            id: document.id,
            title: document.title,
            roles: document.roles,
            href: `/manage/${organization.id}/documents/${document.id}`,
          }))}
        />
      )}
    </Panel>
  );
}

export function Settings({
  organization,
  csrfToken,
}: Pick<Props, "organization" | "csrfToken">) {
  return (
    <Panel
      title="Delete organization"
      description="Removes its memberships, documents and files. This cannot be undone"
    >
      <ActionForm
        csrfToken={csrfToken}
        intent="organization.delete"
        ids={{ org_id: organization.id }}
        className="flex flex-col items-start gap-4"
      >
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" name="confirm" value="yes" required />
          Delete {organization.name} permanently
        </label>
        <SubmitButton variant="destructive" loadingText="Deleting" successText="Deleted">
          Delete organization
        </SubmitButton>
      </ActionForm>
    </Panel>
  );
}
