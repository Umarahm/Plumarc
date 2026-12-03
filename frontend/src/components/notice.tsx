import { Frame, FramePanel } from "@/components/reui/frame";
import { buttonVariants } from "@/components/ui/button";
import type { Failure } from "@/lib/api";

export function Notice({
  title,
  text,
  children,
}: {
  title: string;
  text: string;
  children?: React.ReactNode;
}) {
  return (
    <Frame className="w-full max-w-xl">
      <FramePanel className="flex flex-col items-start gap-4 p-6">
        <div className="flex flex-col gap-2">
          <h1 className="text-xl font-semibold">{title}</h1>
          <p className="text-sm text-muted-foreground">{text}</p>
        </div>
        {children}
      </FramePanel>
    </Frame>
  );
}

const PROBLEMS: Record<Failure, { title: string; text: string; href: string; action: string }> = {
  expired: {
    title: "Your session ended",
    text: "Sign in again to continue",
    href: "/auth/login",
    action: "Sign in again",
  },
  forbidden: {
    title: "Not allowed",
    text: "Your role cannot open this",
    href: "/",
    action: "Back to overview",
  },
  "not-found": {
    title: "Not found",
    text: "It does not exist, or your role cannot manage it",
    href: "/",
    action: "Back to overview",
  },
  unavailable: {
    title: "Your access could not be checked",
    text: "A service did not respond, so nothing is shown",
    href: "/",
    action: "Try again",
  },
};

export function ProblemNotice({ problem }: { problem: Failure }) {
  const { title, text, href, action } = PROBLEMS[problem];
  return (
    <Notice title={title} text={text}>
      {/* A full navigation: Auth0 routes must not be prefetched, and retry needs a reload. */}
      <a href={href} className={buttonVariants()}>
        {action}
      </a>
    </Notice>
  );
}
