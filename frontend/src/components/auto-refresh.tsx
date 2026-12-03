"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Spinner } from "@/components/ui/spinner";

const EVERY_MS = 3000;
const LIMIT = 40; // two minutes

/** Reloads the page's data while background work is running, then gives up. */
export function AutoRefresh() {
  const router = useRouter();
  const [count, setCount] = useState(0);

  useEffect(() => {
    if (count >= LIMIT) return;
    const timer = setTimeout(() => {
      router.refresh();
      setCount(count + 1);
    }, EVERY_MS);
    return () => clearTimeout(timer);
  }, [count, router]);

  return (
    <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
      {/* Spins only while the page is still checking. The text says the same. */}
      {count < LIMIT && <Spinner aria-hidden />}
      {count < LIMIT
        ? "Processing. This page updates by itself"
        : "Still not finished. Processing may have failed: use Try again below"}
    </p>
  );
}
