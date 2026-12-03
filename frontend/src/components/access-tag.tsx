import { label } from "@/lib/roles";

// The product's signature: every view of company data says whose access produced it.
export function AccessTag({
  role,
  organization,
}: {
  role: string;
  organization: string;
}) {
  return (
    <span className="inline-flex w-fit max-w-full items-center rounded-sm border border-brand/50 text-xs">
      <span className="border-r border-brand/50 px-2 py-1 font-medium whitespace-nowrap">
        {label(role)}
      </span>
      <span className="truncate px-2 py-1 text-muted-foreground">{organization}</span>
    </span>
  );
}
