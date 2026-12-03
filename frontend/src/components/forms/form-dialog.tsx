"use client";

import { Add01Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { useState } from "react";
import { CloseContext } from "@/components/forms/action-form";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";

/** A button that opens a form on demand. The form closes it after success. */
export function FormDialog({
  trigger,
  title,
  description,
  variant = "default",
  add = false,
  children,
}: {
  trigger: string;
  title: string;
  description?: string;
  variant?: React.ComponentProps<typeof Button>["variant"];
  add?: boolean;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant={variant} size={add ? "default" : "sm"} />}>
        {add && <HugeiconsIcon icon={Add01Icon} strokeWidth={1.5} data-icon="inline-start" />}
        {trigger}
      </DialogTrigger>
      <DialogContent className="gap-4">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </DialogHeader>
        <CloseContext value={() => setOpen(false)}>{children}</CloseContext>
      </DialogContent>
    </Dialog>
  );
}
