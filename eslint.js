import js from '@eslint/js';
import boundariesPlugin from 'eslint-plugin-boundaries';
import importX from 'eslint-plugin-import-x';
import jsxA11y from 'eslint-plugin-jsx-a11y';
import reactHooks from 'eslint-plugin-react-hooks';
import simpleImportSort from 'eslint-plugin-simple-import-sort';
import globals from 'globals';
import tseslint from 'typescript-eslint';

export { tseslint };

// The plugin's declarations describe its CommonJS module, not the plugin object an import gives.
export const boundaries = /** @type {import('eslint').ESLint.Plugin} */ (
  /** @type {unknown} */ (boundariesPlugin)
);

/** The extensions of a repository's TypeScript half. */
export const HALF_EXTENSIONS = ['ts', 'tsx', 'mts', 'cts', 'astro', 'js', 'mjs', 'cjs'];

const EXT = `{${HALF_EXTENSIONS.join(',')}}`;

/** Every file of the half. */
export const HALF_GLOBS = [`**/*.${EXT}`];

/** Tests. */
export const TEST_GLOBS = [
  `**/*.test.${EXT}`,
  `**/*.spec.${EXT}`,
  `**/test-*.${EXT}`,
  `**/tests/**/*.${EXT}`,
  `**/e2e/**/*.${EXT}`,
];

/** Scripts. */
export const SCRIPT_GLOBS = [`**/scripts/**/*.${EXT}`];

/** Files that run under Node and are linted without type information. */
export const TOOLING_GLOBS = [`**/*.config.${EXT}`, `**/eslint.config.${EXT}`, ...SCRIPT_GLOBS];

/** Files with no size or complexity ceiling. */
const UNBOUNDED_GLOBS = [...TEST_GLOBS, `**/*.stories.${EXT}`];

const CODE_LINES = { skipBlankLines: true, skipComments: true };

/**
 * The blocks with every pattern read from the repository's root, wherever ESLint runs.
 *
 * @param {string} root
 * @param {import('eslint').Linter.Config[]} blocks
 * @returns {import('eslint').Linter.Config[]}
 */
const readFrom = (root, blocks) => blocks.map((block) => ({ ...block, basePath: root }));

/**
 * The options of `boundaries/dependencies` under which an import no policy allows is refused.
 *
 * @param {readonly object[]} policies
 * @returns {import('eslint').Linter.RuleEntry}
 */
const onlyAllowed = (policies) => [
  'error',
  { default: 'disallow', checkAllOrigins: true, checkUnknownLocals: true, policies },
];

/**
 * The parts of one repository and what each may import: each folder an element, the files directly under a split
 * folder a file category; a file in neither is refused, and so is an import of it.
 *
 * @param {string} root the repository's root, which every pattern is read from
 * @param {readonly object[]} elements the folders, as the setting `boundaries/elements` takes them
 * @param {readonly object[]} files the files directly under a split folder, as the setting `boundaries/files` takes them
 * @param {readonly object[]} policies what each part may import, as `boundaries/dependencies` takes them
 * @param {readonly object[]} testPolicies what tests may import beside that
 * @returns {import('eslint').Linter.Config[]}
 */
export function layers(root, elements, files, policies, testPolicies = []) {
  return readFrom(root, [
    {
      files: HALF_GLOBS,
      ignores: TOOLING_GLOBS,
      plugins: { boundaries },
      settings: {
        'boundaries/root-path': root,
        'boundaries/elements': elements,
        'boundaries/files': files,
        'boundaries/legacy-templates': false,
        'import/resolver': { typescript: { alwaysTryTypes: true } },
      },
      rules: {
        'boundaries/dependencies': onlyAllowed(policies),
        'boundaries/no-unknown-files': 'error',
      },
    },
    {
      files: TEST_GLOBS,
      ignores: TOOLING_GLOBS,
      rules: { 'boundaries/dependencies': onlyAllowed([...policies, ...testPolicies]) },
    },
  ]);
}

/**
 * The shared set.
 *
 * @param {string} root the repository's root, which every pattern of the set is read from
 * @returns {import('eslint').Linter.Config[]}
 */
export default function lint(root) {
  return readFrom(root, [
    { ignores: ['**/dist/**', '**/coverage/**', '**/node_modules/**', '**/*.tsbuildinfo'] },
    js.configs.recommended,
    ...tseslint.configs.strictTypeChecked,
    ...tseslint.configs.stylisticTypeChecked,
    { languageOptions: { parserOptions: { projectService: true } } },
    importX.flatConfigs.typescript,
    { settings: { 'import-x/extensions': HALF_EXTENSIONS.map((extension) => `.${extension}`) } },
    {
      files: HALF_GLOBS,
      ignores: TOOLING_GLOBS,
      plugins: {
        // The plugin's own types do not fit ESLint's plugin type: its `configs.flat` is a group of configs.
        'react-hooks': /** @type {import('eslint').ESLint.Plugin} */ (reactHooks),
        'jsx-a11y': jsxA11y,
      },
      rules: {
        ...reactHooks.configs.recommended.rules,
        'react-hooks/exhaustive-deps': 'error',
        'react-hooks/incompatible-library': 'error',
        'react-hooks/unsupported-syntax': 'error',
        ...jsxA11y.flatConfigs.recommended.rules,
      },
    },
    {
      files: HALF_GLOBS,
      plugins: { 'simple-import-sort': simpleImportSort, 'import-x': importX },
      rules: {
        'simple-import-sort/imports': 'error',
        'simple-import-sort/exports': 'error',
        'import-x/no-cycle': 'error',
      },
    },
    {
      rules: {
        '@typescript-eslint/no-unused-vars': [
          'error',
          { argsIgnorePattern: '^_', varsIgnorePattern: '^_', caughtErrorsIgnorePattern: '^_' },
        ],
      },
    },
    { ignores: UNBOUNDED_GLOBS, rules: { complexity: ['error', 15], 'max-depth': ['error', 4] } },
    {
      files: ['**/*.ts'],
      ignores: UNBOUNDED_GLOBS,
      rules: { 'max-lines-per-function': ['error', { max: 80, ...CODE_LINES }] },
    },
    {
      files: ['**/*.tsx'],
      ignores: UNBOUNDED_GLOBS,
      rules: { 'max-lines-per-function': ['error', { max: 150, ...CODE_LINES }] },
    },
    { files: TEST_GLOBS, rules: { '@typescript-eslint/require-await': 'off' } },
    { ...tseslint.configs.disableTypeChecked, files: TOOLING_GLOBS },
    { files: TOOLING_GLOBS, languageOptions: { globals: globals.node } },
  ]);
}
