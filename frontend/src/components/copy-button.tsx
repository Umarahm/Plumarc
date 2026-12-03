"use client";

import { useState } from "react";
import { StatefulButton, type ButtonState } from "@/components/motion/stateful-button";

export function CopyButton({ value, children = "Copy" }: { value: string; children?: string }) {
  const [state, setState] = useState<ButtonState>("idle");

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setState("success");
    } catch {
      setState("error"); // clipboard access can be denied
    }
    setTimeout(() => setState("idle"), 1500);
  }

  return (
    <StatefulButton
      type="button"
      variant="outline"
      size="sm"
      state={state}
      successText="Copied"
      errorText="Copy failed"
      onClick={copy}
    >
      {children}
    </StatefulButton>
  );
}
