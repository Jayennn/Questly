/**
 * Jest, configured for Expo.
 *
 * `jest-expo` supplies the parts a plain Jest config gets wrong in this project:
 * the Babel transform `babel-preset-expo` expects, the `react-native` module
 * mapping, and asset stubs for the image and font imports the screens make. It
 * pins the Jest 30 transform itself, because the upstream React Native preset
 * still ships `babel-jest@29` and a bare `babel-jest` would resolve to whichever
 * copy hoisting happened to put first.
 *
 * The tests are unit tests over `src/lib`: pure functions, no rendering. That is
 * why there is no `@testing-library/react-native` here — a component test would
 * need it, and a dependency nothing imports is a dependency that rots.
 *
 * `testMatch` is narrow on purpose. Expo's router treats every file under
 * `src/app` as a screen, and a `*.test.tsx` there would be bundled as a route.
 */
/** @type {import('jest').Config} */
module.exports = {
  preset: "jest-expo",
  roots: ["<rootDir>/src"],
  testMatch: ["**/__tests__/**/*.test.ts", "**/__tests__/**/*.test.tsx"],
};
