import { Badge } from "@/components/reui/badge";
import { Frame, FramePanel } from "@/components/reui/frame";
import type { Passage } from "@/lib/api";
import { highlight } from "@/lib/highlight";
import { CLASSIFICATION_BADGE, label } from "@/lib/roles";
import { cn } from "@/lib/utils";

// Markdown heading marks are noise in a passage. Quotes get the same treatment,
// so they still match.
const plain = (text: string) => text.replace(/^#{1,6} +/gm, "");

/** One passage from a document: where it is from, and the text itself. */
export function SourceCard({
  passage,
  number,
  quotes = [],
  active = false,
  id,
}: {
  passage: Passage;
  number: number;
  /** Exact pieces of the content to mark. */
  quotes?: string[];
  active?: boolean;
  id?: string;
}) {
  return (
    <Frame id={id} className={cn("scroll-mt-20", active && "ring-2 ring-primary")}>
      <FramePanel className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="grid size-5 place-items-center rounded-sm border font-mono text-xs tabular-nums">
            {number}
          </span>
          <span className="font-medium">{passage.title}</span>
          <Badge variant={CLASSIFICATION_BADGE[passage.classification]}>
            {label(passage.classification)}
          </Badge>
          {passage.page !== null && (
            <span className="text-muted-foreground">Page {passage.page}</span>
          )}
        </div>
        <p
          className={cn(
            "text-sm break-words whitespace-pre-line text-muted-foreground",
            // A quote could be below a cut-off, so quoted sources show in full.
            quotes.length === 0 && "line-clamp-6",
          )}
        >
          {highlight(plain(passage.content), quotes.map(plain)).map((segment, index) =>
            segment.marked ? (
              <mark key={index} className="rounded-sm bg-brand/25 text-foreground">
                {segment.text}
              </mark>
            ) : (
              segment.text
            ),
          )}
        </p>
      </FramePanel>
    </Frame>
  );
}
