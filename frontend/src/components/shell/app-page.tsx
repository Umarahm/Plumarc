import { redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";
import { ProblemNotice } from "@/components/notice";
import { Alert, AlertDescription } from "@/components/reui/alert";
import { AppShell } from "@/components/shell/app-shell";
import type { Section } from "@/components/shell/nav";
import { Spinner } from "@/components/ui/spinner";
import { load, type Account, type Loaded } from "@/lib/api";
import { auth0 } from "@/lib/auth0";
import { csrfToken } from "@/lib/csrf";
import { errorMessage } from "@/lib/manage-errors";

export type PageContext = { account: Account; csrfToken: string };

type Query = Promise<Record<string, string | string[] | undefined>>;

type Props<T> = {
  active: Section;
  searchParams?: Query;
  /** The page's data. Pages without any leave this out. */
  fetch?: (account: Account) => Promise<Loaded<T>>;
  render: (data: T, context: PageContext, query: Awaited<Query>) => React.ReactNode;
  /** Shown to visitors without a session. By default they are sent home. */
  signedOut?: React.ReactNode;
};

/** The frame every page shares: session, account, data, problems and messages. */
export function AppPage<T = null>(props: Props<T>) {
  return (
    <Suspense
      fallback={
        <AppShell active={props.active}>
          <div className="grid min-h-64 flex-1 place-items-center">
            <Spinner className="size-6 text-muted-foreground" />
          </div>
        </AppShell>
      }
    >
      <Content {...props} />
    </Suspense>
  );
}

async function Content<T>({ active, searchParams, fetch, render, signedOut }: Props<T>) {
  await connection();
  const session = await auth0.getSession();
  if (!session) {
    if (signedOut) return signedOut;
    redirect("/");
  }

  const token = csrfToken(session.internal.sid);
  const [account, query] = await Promise.all([load<Account>("/v1/me"), searchParams]);
  const frame = { user: session.user, csrfToken: token, active };

  if (account.status !== "ok") {
    return (
      <AppShell {...frame}>
        <ProblemNotice problem={account.status} />
      </AppShell>
    );
  }

  const result = fetch ? await fetch(account.data) : { status: "ok" as const, data: null as T };
  // Set by the redirect after a form posted without JavaScript.
  const error = errorMessage(query?.error);

  return (
    <AppShell {...frame} account={account.data}>
      {error && (
        <Alert variant="destructive">
          <AlertDescription className="col-span-2 col-start-1">{error}</AlertDescription>
        </Alert>
      )}
      {result.status === "ok" ? (
        render(result.data, { account: account.data, csrfToken: token }, query ?? {})
      ) : (
        <ProblemNotice problem={result.status} />
      )}
    </AppShell>
  );
}
