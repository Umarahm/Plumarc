import { OrganizationView } from "@/components/manage/organization-view";
import { AppPage } from "@/components/shell/app-page";
import { load, type OrganizationDetail } from "@/lib/api";
import { isId } from "@/lib/manage-actions";

export default function Organization({ params, searchParams }: PageProps<"/manage/[orgId]">) {
  return (
    <AppPage
      active="manage"
      searchParams={searchParams}
      fetch={async () => {
        const { orgId } = await params;
        // The id becomes part of a backend URL.
        if (!isId(orgId)) return { status: "not-found" };
        return load<OrganizationDetail>(`/v1/admin/organizations/${orgId}`);
      }}
      render={(organization, context, query) => (
        <OrganizationView organization={organization} tab={query.tab} {...context} />
      )}
    />
  );
}
