import { AccessMatrix } from "@/components/access-matrix";
import { Panel } from "@/components/panel";
import { Brand } from "@/components/shell/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { buttonVariants } from "@/components/ui/button";

export function SignedOutView() {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b bg-card">
        <div className="mx-auto flex h-14 w-full max-w-6xl items-center justify-between px-4 sm:px-8">
          <Brand />
          <ThemeToggle />
        </div>
      </header>
      <main className="page-enter mx-auto grid w-full max-w-6xl flex-1 content-center items-center gap-12 px-4 py-12 sm:px-8 lg:grid-cols-[2fr_3fr]">
        <div className="flex flex-col items-start gap-6">
          <h1 className="text-4xl font-semibold tracking-tight text-balance">
            Company answers, limited to what you are allowed to see
          </h1>
          <p className="max-w-md text-lg text-muted-foreground">
            Each role opens its own documents, and search never reads past that line
          </p>
          {/* A full navigation: the Auth0 route must not be prefetched. */}
          <a href="/auth/login" className={buttonVariants({ size: "lg" })}>
            Sign in
          </a>
        </div>

        <figure className="flex min-w-0 flex-col gap-3">
          <Panel title="Access policy" description="Northwind" flush>
            <AccessMatrix
              caption="Example of which roles can open which documents"
              roles={["customer", "intern", "employee", "hr"]}
              rows={[
                { id: "refunds", title: "Refund policy", roles: ["customer", "intern", "employee", "hr"] },
                { id: "handbook", title: "Employee handbook", roles: ["intern", "employee", "hr"] },
                { id: "salary", title: "Salary bands", roles: ["hr"] },
              ]}
            />
          </Panel>
          <figcaption className="text-xs text-muted-foreground">
            Example with made-up documents
          </figcaption>
        </figure>
      </main>
    </div>
  );
}
