"use client";

import { Menu01Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";

/** The sidebar's links behind a menu button on small screens. */
export function MobileNav({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        render={<Button variant="ghost" size="icon" className="md:hidden" />}
        aria-label="Open menu"
      >
        <HugeiconsIcon icon={Menu01Icon} strokeWidth={1.5} />
      </DialogTrigger>
      <DialogContent className="gap-4">
        <DialogTitle>Menu</DialogTitle>
        {/* Following a link closes the menu. */}
        <div onClick={() => setOpen(false)}>{children}</div>
      </DialogContent>
    </Dialog>
  );
}
