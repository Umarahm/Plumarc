"use client";

import { Moon02Icon, Sun03Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { Button } from "@/components/ui/button";
import { THEME_KEY } from "@/lib/theme";

export function ThemeToggle() {
  function toggle() {
    const dark = document.documentElement.classList.toggle("dark");
    try {
      localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
    } catch {
      // Storage can be blocked; the choice then lasts until reload.
    }
  }

  // Both icons are rendered and CSS picks one, so the server needs no theme.
  return (
    <Button variant="ghost" size="icon" onClick={toggle} aria-label="Switch between light and dark">
      <HugeiconsIcon icon={Moon02Icon} strokeWidth={1.5} className="dark:hidden" />
      <HugeiconsIcon icon={Sun03Icon} strokeWidth={1.5} className="hidden dark:block" />
    </Button>
  );
}
