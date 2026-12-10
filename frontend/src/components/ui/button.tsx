import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";
import { cn } from "@/utils/classes";

const buttonVariants = cva("ui-button", {
  variants: {
    variant: { default: "ui-button-primary", outline: "ui-button-outline", ghost: "ui-button-ghost" },
    size: { default: "", compact: "ui-button-compact", icon: "ui-button-icon" },
  },
  defaultVariants: { variant: "outline", size: "default" },
});

export function Button({
  className, variant, size, type = "button", ...props
}: ComponentProps<"button"> & VariantProps<typeof buttonVariants>) {
  return <button type={type} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}
