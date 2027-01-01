import type { ESLint, Linter } from 'eslint';

/** The extensions of a repository's TypeScript half. */
export declare const HALF_EXTENSIONS: string[];
/** Every file of the half. */
export declare const HALF_GLOBS: string[];
/** Tests. */
export declare const TEST_GLOBS: string[];
/** Scripts. */
export declare const SCRIPT_GLOBS: string[];
/** Files that run under Node and are linted without type information. */
export declare const TOOLING_GLOBS: string[];

/** The plugins a repository's own lines name: a second install of one is refused by ESLint. */
export declare const tseslint: typeof import('typescript-eslint').default;
export declare const boundaries: ESLint.Plugin;

/**
 * The parts of one repository and what each may import: each folder an element, the files directly under a split
 * folder a file category; a file in neither is refused, and so is an import of it.
 */
export declare function layers(
  root: string,
  elements: readonly object[],
  files: readonly object[],
  policies: readonly object[],
  testPolicies?: readonly object[],
): Linter.Config[];

/** The shared set, every pattern read from the repository's root. */
export default function lint(root: string): Linter.Config[];
