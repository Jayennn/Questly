'use client';
import { ActivityIndicator } from 'react-native';
import React from 'react';
import { tva } from '@gluestack-ui/utils/nativewind-utils';
import { styled } from 'nativewind';


/**
 * `styled()`'s generic inference over `ActivityIndicator`'s props produces a
 * union too large for TypeScript to represent (TS2590). The argument is widened
 * before the call so no inference happens, and the result is narrowed back to
 * the props the spinner actually accepts.
 */
const StyledActivityIndicator = styled(
  ActivityIndicator as unknown as React.ComponentType<Record<string, unknown>>,
  { className: { target: 'style', nativeStyleToProp: { color: true } } },
) as React.ComponentType<
  React.ComponentProps<typeof ActivityIndicator> & { className?: string }
>;
const spinnerStyle = tva({});

const Spinner = React.forwardRef<
  React.ComponentRef<typeof ActivityIndicator>,
  React.ComponentProps<typeof ActivityIndicator>
>(function Spinner(
  {
    className,
    color,
    focusable = false,
    'aria-label': ariaLabel = 'loading',
    ...props
  },
  ref
) {
  return (
    <StyledActivityIndicator
      ref={ref}
      focusable={focusable}
      aria-label={ariaLabel}
      {...props}
      color={color}
      className={spinnerStyle({ class: className })}
    />
  );
});

Spinner.displayName = 'Spinner';

export { Spinner };
