import {
  Building03Icon,
  Home01Icon,
  MessageQuestionIcon,
  Search01Icon,
} from "@hugeicons/core-free-icons";
import { HugeiconsIcon, type IconSvgElement } from "@hugeicons/react";
import Link from "next/link";
import type { Account } from "@/lib/api";
import { cn } from "@/lib/utils";

export type Section = "overview" | "ask" | "search" | "manage";

type Item = { section: Section; href: string; label: string; icon: IconSvgElement };

/** Only the places this account can use. The backend enforces it either way. */
export function navItems(account?: Account): Item[] {
  const items: Item[] = [
    { section: "overview", href: "/", label: "Overview", icon: Home01Icon },
  ];
  if (account?.actions.includes("documents:list")) {
    items.push(
      { section: "ask", href: "/ask", label: "Ask", icon: MessageQuestionIcon },
      { section: "search", href: "/search", label: "Search", icon: Search01Icon },
    );
  }
  if (account?.actions.includes("organization:manage")) {
    const own = !account.platform_admin && account.membership;
    items.push({
      section: "manage",
      href: own ? `/manage/${own.org_id}` : "/manage",
      label: own ? "Manage organization" : "Organizations",
      icon: Building03Icon,
    });
  }
  return items;
}

export function Nav({ items, active }: { items: Item[]; active: Section }) {
  return (
    <nav aria-label="Main" className="flex flex-col gap-1">
      {items.map((item) => (
        <Link
          key={item.section}
          href={item.href}
          aria-current={item.section === active ? "page" : undefined}
          className={cn(
            "relative flex h-9 items-center gap-2 rounded-md px-3 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
            item.section === active &&
              "bg-muted font-medium text-foreground before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-brand",
          )}
        >
          <HugeiconsIcon icon={item.icon} strokeWidth={1.5} className="size-4" />
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
