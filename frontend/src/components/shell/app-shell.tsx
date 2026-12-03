import { Logout03Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { AccessTag } from "@/components/access-tag";
import { Brand } from "@/components/shell/brand";
import { MobileNav } from "@/components/shell/mobile-nav";
import { Nav, navItems, type Section } from "@/components/shell/nav";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import type { Account } from "@/lib/api";
import { CSRF_FIELD } from "@/lib/csrf-names";

export type User = { name?: string; email?: string };

/** The console frame: sidebar, top bar and page. */
export function AppShell({
  account,
  user,
  csrfToken,
  active,
  children,
}: {
  account?: Account;
  user?: User;
  csrfToken?: string;
  active: Section;
  children: React.ReactNode;
}) {
  const nav = <Nav items={navItems(account)} active={active} />;
  const access = account?.membership ? (
    <AccessTag role={account.membership.role} organization={account.membership.org_name} />
  ) : account?.platform_admin ? (
    <AccessTag role="Platform" organization="All organizations" />
  ) : null;

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[240px_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh flex-col border-r bg-card md:flex">
        <div className="flex h-14 items-center border-b px-4">
          <Brand />
        </div>
        <div className="flex-1 overflow-y-auto p-3">{nav}</div>
        {access && <div className="border-t p-4">{access}</div>}
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-10 flex h-14 items-center gap-2 border-b bg-card px-3 sm:px-6">
          <MobileNav>
            {nav}
            {access && <div className="mt-4 border-t pt-4">{access}</div>}
          </MobileNav>
          <span className="md:hidden">
            <Brand />
          </span>
          <div className="ml-auto flex items-center gap-2">
            <ThemeToggle />
            {user && (
              <span className="hidden max-w-64 truncate text-sm text-muted-foreground lg:inline">
                {user.email ?? user.name}
              </span>
            )}
            {csrfToken && (
              // A plain form: signing out must work even if scripts fail.
              <form method="post" action="/auth/logout">
                <input type="hidden" name={CSRF_FIELD} value={csrfToken} />
                <Button type="submit" variant="outline">
                  <HugeiconsIcon icon={Logout03Icon} strokeWidth={1.5} data-icon="inline-start" />
                  Sign out
                </Button>
              </form>
            )}
          </div>
        </header>
        <main className="page-enter mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 p-4 sm:p-6 lg:p-8">
          {children}
        </main>
      </div>
    </div>
  );
}
