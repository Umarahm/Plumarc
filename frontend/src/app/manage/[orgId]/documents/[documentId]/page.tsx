import { DocumentView } from "@/components/manage/document-view";
import { AppPage } from "@/components/shell/app-page";
import { load, type DocumentDetail } from "@/lib/api";
import { isId } from "@/lib/manage-actions";

export default function Document({
  params,
  searchParams,
}: PageProps<"/manage/[orgId]/documents/[documentId]">) {
  return (
    <AppPage
      active="manage"
      searchParams={searchParams}
      fetch={async () => {
        const { orgId, documentId } = await params;
        // Both ids become part of a backend URL.
        if (!isId(orgId) || !isId(documentId)) return { status: "not-found" };
        const loaded = await load<DocumentDetail>(
          `/v1/admin/organizations/${orgId}/documents/${documentId}`,
        );
        return loaded.status === "ok"
          ? { status: "ok", data: { orgId, document: loaded.data } }
          : loaded;
      }}
      render={(data, context) => <DocumentView {...data} {...context} />}
    />
  );
}
