import Link from "next/link";
import { FilterTable } from "@/components/filter-table";
import { ActionForm, SubmitButton } from "@/components/forms/action-form";
import { FormDialog } from "@/components/forms/form-dialog";
import { PageHeader } from "@/components/page-header";
import { Panel } from "@/components/panel";
import { buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import type { Organization } from "@/lib/api";

export function NewOrganizationForm({ csrfToken }: { csrfToken: string }) {
  return (
    <ActionForm
      csrfToken={csrfToken}
      intent="organization.create"
      reset
      className="flex flex-col gap-4"
    >
      <label className="flex flex-col gap-2">
        Name
        <Input name="name" required maxLength={200} autoComplete="off" />
      </label>
      <SubmitButton className="self-end" loadingText="Creating" successText="Created">
        Create organization
      </SubmitButton>
    </ActionForm>
  );
}

export function OrganizationListView({
  organizations,
  canCreate,
  csrfToken,
}: {
  organizations: Organization[];
  canCreate: boolean;
  csrfToken: string;
}) {
  return (
    <>
      <PageHeader
        title="Organizations"
        description="Each organization has its own people, documents and access rules"
        actions={
          canCreate && (
            <FormDialog trigger="New organization" title="New organization" add>
              <NewOrganizationForm csrfToken={csrfToken} />
            </FormDialog>
          )
        }
      />
      <Panel title={canCreate ? "All organizations" : "Your organization"} flush>
        <FilterTable
          name="organizations"
          columns={2}
          empty="No organizations yet"
          head={
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead className="text-right">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          }
          rows={organizations.map((organization) => ({
            key: organization.id,
            text: organization.name,
            row: (
              <>
                <TableCell className="font-medium">{organization.name}</TableCell>
                <TableCell className="text-right">
                  <Link
                    href={`/manage/${organization.id}`}
                    className={buttonVariants({ variant: "outline", size: "sm" })}
                  >
                    Manage
                    <span className="sr-only"> {organization.name}</span>
                  </Link>
                </TableCell>
              </>
            ),
          }))}
        />
      </Panel>
    </>
  );
}
