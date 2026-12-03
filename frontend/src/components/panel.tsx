import {
  Frame,
  FrameDescription,
  FrameHeader,
  FramePanel,
  FrameTitle,
} from "@/components/reui/frame";
import { cn } from "@/lib/utils";

/** One titled block of a page, built on ReUI's Frame. */
export function Panel({
  title,
  description,
  className,
  flush = false,
  children,
}: {
  title: string;
  description?: string;
  className?: string;
  /** Content, such as a table, that meets the panel's edges. */
  flush?: boolean;
  children: React.ReactNode;
}) {
  return (
    <Frame className="min-w-0">
      <FrameHeader>
        <FrameTitle>
          <h2>{title}</h2>
        </FrameTitle>
        {description && <FrameDescription>{description}</FrameDescription>}
      </FrameHeader>
      <FramePanel className={cn(flush && "p-0", className)}>{children}</FramePanel>
    </Frame>
  );
}
