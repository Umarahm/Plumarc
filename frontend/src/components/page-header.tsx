import Link from "next/link";
import { Fragment } from "react";

export function PageHeader({
  title,
  description,
  crumbs = [],
  actions,
  children,
}: {
  title: string;
  description?: string;
  crumbs?: { href: string; label: string }[];
  actions?: React.ReactNode;
  /** Badges shown beside the title. */
  children?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-2">
      {crumbs.length > 0 && (
        <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-2 text-sm">
          {crumbs.map((crumb) => (
            <Fragment key={crumb.href}>
              <Link href={crumb.href} className="text-primary underline-offset-4 hover:underline">
                {crumb.label}
              </Link>
              <span aria-hidden className="text-muted-foreground">
                /
              </span>
            </Fragment>
          ))}
        </nav>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-wrap items-center gap-3">
          <h1 className="text-xl font-semibold break-words">{title}</h1>
          {children}
        </div>
        {actions}
      </div>
      {description && <p className="max-w-2xl text-sm text-muted-foreground">{description}</p>}
    </div>
  );
}
