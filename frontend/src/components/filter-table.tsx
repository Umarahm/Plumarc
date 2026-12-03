"use client";

import { Search01Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { useId, useState } from "react";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHeader, TableRow } from "@/components/ui/table";

export type FilterRow = { key: string; text: string; row: React.ReactNode };

/** A table with a search box. Rows are rendered by the server. */
export function FilterTable({
  name,
  head,
  rows,
  columns,
  empty,
  actions,
}: {
  name: string;
  head: React.ReactNode;
  rows: FilterRow[];
  columns: number;
  empty: string;
  actions?: React.ReactNode;
}) {
  const [query, setQuery] = useState("");
  const id = useId();
  const needle = query.trim().toLowerCase();
  const shown = rows.filter((row) => row.text.toLowerCase().includes(needle));

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b p-3">
        <div className="relative w-full sm:w-64">
          <label htmlFor={id} className="sr-only">
            Search {name}
          </label>
          <HugeiconsIcon
            icon={Search01Icon}
            strokeWidth={1.5}
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            id={id}
            type="search"
            placeholder={`Search ${name}`}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className="pl-9"
          />
        </div>
        {actions}
      </div>
      <Table>
        <TableHeader className="bg-muted/50">{head}</TableHeader>
        <TableBody>
          {shown.length > 0 ? (
            shown.map((row) => <TableRow key={row.key}>{row.row}</TableRow>)
          ) : (
            <TableRow>
              <TableCell colSpan={columns} className="h-24 text-center text-muted-foreground">
                {rows.length === 0 ? empty : `Nothing matches "${query.trim()}"`}
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
      <p className="border-t px-4 py-2 text-xs text-muted-foreground tabular-nums">
        {shown.length} of {rows.length} {name}
      </p>
    </div>
  );
}
