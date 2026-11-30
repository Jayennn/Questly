/**
 * The type declarations Expo's generator would otherwise be the only source of.
 *
 * `expo-env.d.ts` is written by `expo start` and is gitignored, so a clean
 * checkout — which is what CI is — has no `expo/types` in scope. Without it, the
 * global stylesheet import and the CSS module import fail with TS2307, because
 * the wildcard declarations for CSS live in `expo/types/global.d.ts`.
 *
 * This file is tracked and does the same job, so `tsc --noEmit` means the same
 * thing on a laptop and on a runner. `tsconfig.json`'s include list already
 * matches every TypeScript file under the project, which covers this one; it does
 * not need a second entry.
 *
 * Keep it a reference and nothing else: anything declared here would be a second
 * definition of a type Expo owns.
 */
/// <reference types="expo/types" />
