import type { BadgeVariant } from "@/components/reui/badge";

// Mirrors the values the database accepts. The backend validates them.
export const ROLES = ["customer", "intern", "employee", "manager", "hr", "admin"] as const;
export const CLASSIFICATIONS = ["public", "internal", "restricted"] as const;

export type Role = (typeof ROLES)[number];
export type Classification = (typeof CLASSIFICATIONS)[number];

export function label(value: string): string {
  return value === "hr" ? "HR" : value.charAt(0).toUpperCase() + value.slice(1);
}

export const CLASSIFICATION_BADGE: Record<Classification, BadgeVariant> = {
  public: "success-light",
  internal: "info-light",
  restricted: "warning-light",
};

export const VERSION_STATUS = {
  uploaded: { text: "Waiting to be scanned", badge: "info-light" },
  scanning: { text: "Scanning", badge: "info-light" },
  pending_approval: { text: "Waiting for review", badge: "warning-light" },
  approved: { text: "Waiting to be indexed", badge: "info-light" },
  indexing: { text: "Indexing", badge: "info-light" },
  published: { text: "Searchable", badge: "success-light" },
  rejected: { text: "Rejected", badge: "destructive-light" },
  failed: { text: "Failed", badge: "destructive-light" },
  superseded: { text: "Replaced", badge: "outline" },
  withdrawn: { text: "Withdrawn", badge: "destructive-light" },
} as const satisfies Record<string, { text: string; badge: BadgeVariant }>;

export type VersionStatus = keyof typeof VERSION_STATUS;

/** States that change without anyone doing anything. */
export const IN_PROGRESS: VersionStatus[] = ["uploaded", "scanning", "approved", "indexing"];
