import { AppPage } from "@/components/shell/app-page";
import { OverviewView } from "@/components/views/overview-view";
import { SignedOutView } from "@/components/views/signed-out-view";
import { load, type CompanyDocument } from "@/lib/api";

export default function Home() {
  return (
    <AppPage
      active="overview"
      signedOut={<SignedOutView />}
      fetch={async (account) =>
        account.actions.includes("documents:list")
          ? load<CompanyDocument[]>("/v1/documents")
          : { status: "ok", data: [] }
      }
      render={(documents, { account }) => (
        <OverviewView account={account} documents={documents} />
      )}
    />
  );
}
