import { Tick02Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import Link from "next/link";
import { label, ROLES, type Role } from "@/lib/roles";
import { cn } from "@/lib/utils";

export type MatrixRow = { id: string; title: string; roles: Role[]; href?: string };

/** Who can open what: documents down the side, roles across the top. */
export function AccessMatrix({
  rows,
  roles = ROLES,
  caption,
}: {
  rows: MatrixRow[];
  roles?: readonly Role[];
  caption: string;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b bg-muted/50 text-xs text-muted-foreground">
            <th scope="col" className="sticky left-0 bg-card px-4 py-2 text-left font-medium">
              Document
            </th>
            {roles.map((role) => (
              <th key={role} scope="col" className="w-20 px-2 py-2 text-center font-medium">
                {label(role)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-b last:border-0">
              <th scope="row" className="sticky left-0 bg-card px-4 py-2 text-left font-normal">
                {row.href ? (
                  <Link href={row.href} className="text-primary hover:underline">
                    {row.title}
                  </Link>
                ) : (
                  row.title
                )}
              </th>
              {roles.map((role) => {
                const allowed = row.roles.includes(role);
                return (
                  <td key={role} className="px-2 py-2 text-center">
                    <span
                      className={cn(
                        "mx-auto grid size-6 place-items-center rounded-sm border",
                        allowed
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-dashed",
                      )}
                    >
                      {allowed && (
                        <HugeiconsIcon icon={Tick02Icon} strokeWidth={2} className="size-4" />
                      )}
                      <span className="sr-only">{allowed ? "Can open" : "No access"}</span>
                    </span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
