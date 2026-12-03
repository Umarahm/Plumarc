"use client";

// Adapted from beUI's StatefulButton (https://beui.dev/components/motion/button),
// MIT License, Copyright (c) 2026 Saurabh Chauhan. Changed to use this project's
// button styles and icons.

import { Cancel01Icon, Tick02Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useLayoutEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";

export type ButtonState = "idle" | "loading" | "success" | "error";

const EASE_OUT = [0.16, 1, 0.3, 1] as const;
const SWAP = { type: "spring", stiffness: 460, damping: 30, mass: 0.55 } as const;
const BLUR = "blur(6px)";
const ICONS = { success: Tick02Icon, error: Cancel01Icon };

function Label({ text }: { text: string }) {
  const reduce = useReducedMotion();
  const measure = useRef<HTMLSpanElement>(null);
  const [width, setWidth] = useState<number>();

  // The button's width follows the new label instead of jumping to it.
  useLayoutEffect(() => {
    setWidth(measure.current?.offsetWidth || undefined);
  }, [text]);

  return (
    <motion.span
      initial={false}
      animate={{ width }}
      transition={reduce ? { duration: 0 } : SWAP}
      className="relative inline-block overflow-hidden whitespace-nowrap"
    >
      <span ref={measure} aria-hidden className="invisible inline-block">
        {text}
      </span>
      {/* The button's name: only the current label, never the one animating out. */}
      <span className="sr-only">{text}</span>
      <AnimatePresence initial={false}>
        <motion.span
          aria-hidden
          key={text}
          initial={reduce ? { opacity: 0 } : { opacity: 0, y: 14, filter: BLUR }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          exit={reduce ? { opacity: 0 } : { opacity: 0, y: -14, filter: BLUR }}
          transition={reduce ? { duration: 0.15 } : SWAP}
          className="absolute top-0 left-0 inline-block"
        >
          {text}
        </motion.span>
      </AnimatePresence>
    </motion.span>
  );
}

export function StatefulButton({
  state = "idle",
  children,
  loadingText = "Saving",
  successText = "Saved",
  errorText = "Try again",
  disabled,
  ...props
}: Omit<React.ComponentProps<typeof Button>, "children"> & {
  state?: ButtonState;
  children: string;
  loadingText?: string;
  successText?: string;
  errorText?: string;
}) {
  const reduce = useReducedMotion();
  const text = { idle: children, loading: loadingText, success: successText, error: errorText }[
    state
  ];

  return (
    <Button disabled={disabled || state === "loading"} aria-busy={state === "loading"} {...props}>
      <span className="inline-flex items-center" aria-live="polite">
        <AnimatePresence initial={false}>
          {state !== "idle" && (
            <motion.span
              key={state}
              aria-hidden
              initial={{ opacity: 0, width: 0 }}
              animate={{ opacity: 1, width: "1.5rem" }}
              exit={{ opacity: 0, width: 0 }}
              transition={reduce ? { duration: 0 } : { duration: 0.2, ease: EASE_OUT }}
              className="inline-flex shrink-0 overflow-hidden"
            >
              {state === "loading" ? (
                <Spinner />
              ) : (
                <HugeiconsIcon icon={ICONS[state]} strokeWidth={1.5} className="size-4" />
              )}
            </motion.span>
          )}
        </AnimatePresence>
        <Label text={text} />
      </span>
    </Button>
  );
}
