import * as Tooltip from "@radix-ui/react-tooltip";
import type { ReactNode } from "react";

export const TooltipProvider = Tooltip.Provider;

export function Hint({ text, children, side = "right" }: { text: ReactNode; children: ReactNode; side?: "right" | "top" }) {
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content side={side} sideOffset={9} className="tooltip">
          {text}
          <Tooltip.Arrow className="tooltip-arrow" />
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}
