// ReUI Badge (https://reui.io), MIT License. Only the variants this app uses are kept.
import { mergeProps } from "@base-ui/react/merge-props";
import { useRender } from "@base-ui/react/use-render";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "cn";

const badgeVariants = cva(
  "relative inline-flex h-5 w-fit min-w-5 shrink-0 items-center justify-center gap-1 rounded-sm border border-transparent px-1.5 text-xs font-medium whitespace-nowrap",
  {
    variants: {
      variant: {
        outline: "border-border text-muted-foreground",
        "info-light": "border-info/20 bg-info/10 text-info-foreground",
        "success-light": "border-success/20 bg-success/10 text-success-foreground",
        "warning-light": "border-warning/20 bg-warning/10 text-warning-foreground",
        "destructive-light":
          "border-destructive/20 bg-destructive/10 text-destructive-foreground",
      },
    },
    defaultVariants: { variant: "outline" },
  },
);

type BadgeVariant = NonNullable<VariantProps<typeof badgeVariants>["variant"]>;

function Badge({
  className,
  variant,
  render,
  ...props
}: useRender.ComponentProps<"span"> & { variant?: BadgeVariant }) {
  return useRender({
    defaultTagName: "span",
    render,
    props: mergeProps<"span">({ className: cn(badgeVariants({ variant }), className) }, props),
  });
}

export { Badge, type BadgeVariant };
