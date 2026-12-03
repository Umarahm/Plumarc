import { ProblemNotice } from "@/components/notice";
import { PageHeader } from "@/components/page-header";
import { AppPage } from "@/components/shell/app-page";
import { SearchView } from "@/components/views/search-view";

export default function Search() {
  return (
    <AppPage
      active="search"
      render={(_, { account, csrfToken }) =>
        account.actions.includes("documents:list") ? (
          <>
            <PageHeader
              title="Search"
              description="Finds passages in the documents your role can open. It shows the text itself, not a written answer"
            />
            <SearchView csrfToken={csrfToken} />
          </>
        ) : (
          <ProblemNotice problem="forbidden" />
        )
      }
    />
  );
}
