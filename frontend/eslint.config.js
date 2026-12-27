import reactHooks from "eslint-plugin-react-hooks";

const BROWSER = [
  ...["AbortController", "clearInterval", "clearTimeout", "console"],
  ...["document", "getComputedStyle", "setInterval", "setTimeout"],
];
const TESTS = ["Element", "Node"];

const readable = (names) => Object.fromEntries(names.map((name) => [name, "readonly"]));

// Only rules that find mistakes, none about style
export default [
  { ignores: ["dist/"] },
  {
    files: ["**/*.{js,jsx}"],
    languageOptions: {
      globals: readable(BROWSER),
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    linterOptions: { reportUnusedDisableDirectives: "error" },
    rules: {
      "array-callback-return": "error",
      eqeqeq: "error",
      "no-const-assign": "error",
      "no-constant-condition": "error",
      "no-dupe-args": "error",
      "no-dupe-else-if": "error",
      "no-dupe-keys": "error",
      "no-duplicate-case": "error",
      "no-duplicate-imports": "error",
      "no-empty": "error",
      "no-fallthrough": "error",
      "no-self-assign": "error",
      "no-undef": "error",
      "no-unreachable": "error",
      "no-unsafe-negation": "error",
      "no-unsafe-optional-chaining": "error",
      "no-unused-vars": ["error", { ignoreRestSiblings: true }],
      "no-use-before-define": ["error", { functions: false }],
      "prefer-const": "error",
      "use-isnan": "error",
      "valid-typeof": "error",
    },
  },
  reactHooks.configs.flat.recommended,
  { files: ["**/*.test.{js,jsx}"], languageOptions: { globals: readable(TESTS) } },
];
