/**
 * Babel, with the two presets NativeWind v5 needs.
 *
 * `nativewind/babel` is `react-native-css/babel`: it rewrites imports of
 * `react-native` to the CSS-interop components, which is what makes `className`
 * work on a plain `View`. It also installs `react-native-worklets/plugin`, so
 * that plugin must not be listed again here.
 *
 * There is deliberately no `module-resolver` alias: Expo's Metro config already
 * resolves the `@/*` paths from `tsconfig.json`, and a second mapping with a
 * different root is how `@/lib/api` ends up looking for `./lib/api`.
 */
module.exports = function (api) {
  api.cache(true);

  return {
    presets: [["babel-preset-expo"], "nativewind/babel"],
  };
};
