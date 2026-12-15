import type { ReactNode } from "react";

import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";

/**
 * The standard top-level tab header.
 *
 * `Heading size="2xl" tracking-tight` with an optional `xs` tertiary subtitle and
 * an optional right slot (a bell, a pill CTA, or both). `inset` adds the standard
 * `px-5 pt-2 pb-3` bar padding; pass `inset={false}` when the header already sits
 * inside `Screen`'s padded scroll/list content.
 */
export function TabHeader({
  title,
  subtitle,
  leading,
  right,
  inset = true,
  className,
}: {
  title: string;
  subtitle?: string;
  /** Optional leading element, e.g. the Home identity avatar. */
  leading?: ReactNode;
  right?: ReactNode;
  inset?: boolean;
  className?: string;
}) {
  return (
    <HStack
      className={`items-center justify-between gap-3 ${
        inset ? "px-5 pt-2 pb-3" : ""
      } ${className ?? ""}`}
    >
      <HStack className="min-w-0 flex-1 items-center gap-3">
        {leading}
        <VStack className="min-w-0 flex-1 gap-0.5">
          <Heading
            size="2xl"
            bold
            className="tracking-tight text-foreground"
            numberOfLines={1}
          >
            {title}
          </Heading>
          {subtitle ? (
            <Text
              size="xs"
              className="text-tertiary-foreground"
              numberOfLines={1}
            >
              {subtitle}
            </Text>
          ) : null}
        </VStack>
      </HStack>
      {right ? (
        <HStack className="shrink-0 items-center gap-2">{right}</HStack>
      ) : null}
    </HStack>
  );
}
