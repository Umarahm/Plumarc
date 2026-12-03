"use client";

import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <div role="alert" className="w-full max-w-xl">
        <Notice title="This page could not load" text="Try again in a moment">
          <Button onClick={reset}>Try again</Button>
        </Notice>
      </div>
    </main>
  );
}
