import { OrganizationListView } from "@/components/manage/organization-list-view";
import { AppPage } from "@/components/shell/app-page";
import { load, type Organization } from "@/lib/api";

export default function Organizations({ searchParams }: PageProps<"/manage">) {
  return (
    <AppPage
      active="manage"
      searchParams={searchParams}
      fetch={() => load<Organization[]>("/v1/admin/organizations")}
      render={(organizations, { account, csrfToken }) => (
        <OrganizationListView
          organizations={organizations}
          canCreate={account.platform_admin}
          csrfToken={csrfToken}
        />
      )}
    />
  );
}
