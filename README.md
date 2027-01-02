# tai42-lint

One set of lints for many repositories, in two halves:

- **Python**: Ruff and Pyright, as files a repository holds a copy of, vulture and import-linter, which read the
  repository's own tables, and the four tools' versions, as a dependency group.
- **TypeScript**: ESLint, Prettier, the TypeScript strictness and knip, as the npm package `@tai42/lint`.

Two lints read both halves: jscpd finds repeated code, and circular imports are refused in Python by
`check_import_cycles.py` and in TypeScript by the ESLint set.

A GitHub action runs them all, and first checks that the repository holds this release's files and versions and that
the release is the latest. When a release is published, a job opens a pull request in every consumer that moves it
there.

## Take the Python half

1. Copy `python/ruff.toml`, `python/pyrightconfig.json`, `scripts/check_import_cycles.py` and `jscpd.json` into
   `.tai42-lint/` at the repository's root. The folder is never edited by hand.
2. Extend the copy in each `pyproject.toml`, and hold the group `lint` of this repository's `pyproject.toml` in the one
   at the root:

   ```toml
   [dependency-groups]
   lint = [] # the pins of this repository's group
   dev = [{ include-group = "lint" }]

   [tool.ruff]
   extend = ".tai42-lint/ruff.toml"

   [tool.pyright]
   extends = ".tai42-lint/pyrightconfig.json"
   include = ["src", "tests"]
   ```

3. Name the folders in `[tool.vulture] paths` to find unused code, and the contracts in `[tool.importlinter]` to hold
   the layers. Each runs only where its table stands.

   Unused code is scanned twice: production alone, then everything. The first scan leaves out the tests and the code
   only tests read, doubles and fixtures among it, which the project declares in vulture's pattern form, each entry with
   the tests that read it:

   ```toml
   [tool.tai42-lint]
   test-support = [
     "src/app/testing/*", # read by tests/
   ]
   ```

## Take the TypeScript half

1. Copy `jscpd.json` into `.tai42-lint/` at the repository's root.
2. Install `@tai42/lint` in `devDependencies`, and beside it `eslint`, `prettier`, `typescript` and `knip` at the
   versions its `package.json` pins.
3. Name the three configurations:

   ```js
   // eslint.config.js
   import lint from '@tai42/lint/eslint';

   export default [...lint(import.meta.dirname)];
   ```

   ```jsonc
   // package.json
   "prettier": "@tai42/lint/prettier"
   ```

   ```jsonc
   // tsconfig.json
   "extends": "@tai42/lint/tsconfig"
   ```

   `lint` takes the repository's root, which every pattern is read from. The export `layers` declares the repository's
   parts and what each may import, in the terms of eslint-plugin-boundaries: its folders as elements, the files directly
   under a split folder as a file category.

4. Hold the scripts `typecheck`, `lint`, `format:check`, `knip` and `knip:production` in the `package.json` beside the
   lock file, and `typecheck` and `lint` in every package of the workspace. The action runs the scripts beside
   the lock file alone, so `typecheck` and `lint` there must reach every package.

## Break a circle of Python imports

`check_import_cycles.py` refuses files that reach one another through their imports. Beside the file an import names, it
counts the start files (`__init__.py`) Python runs on the way: `from events.store import Store` runs
`events/__init__.py` before `events/store.py`, unless the importing file lies in `events` itself. The start files count
also where the name itself is no tracked file, as a module a build makes or a folder with no start file. A file of the
circle that none of the others imports by name is printed as such:

```
4 files reach one another:
  src/p/__init__.py (run on the way into its package)
  src/p/m.py
  src/q/__init__.py (run on the way into its package)
  src/q/n.py
```

Here `p/__init__.py` imports `p/m.py`, which imports `q/n.py`, which imports another module of `p`, and that runs
`p/__init__.py`. Such a circle counts because whether it loads hangs on which file is imported first: `import p` works,
and `import q.n` fails with `ImportError: cannot import name 'y' from partially initialized module 'q.n'`.

Break it in one of these ways:

- Take the import that comes back out of the start file, and import that name from the module that defines it. A
  package whose modules are all imported by their paths needs no import in its start file.
- Move the definition that is imported back into the package it belongs to, so that the imports run one way.

Moving an import into a function does not break a circle: it counts there too.

## Allow a single line

Every lint stays on everywhere but for what the shared configurations exempt. Where the code is right and no clean
change would satisfy a lint, that single line may allow that one rule, with its reason beside it.

## Run them in CI

Call the action after the job's own install, once per Python project, once per folder with a lock file, and once for
the repository:

```yaml
- uses: tai42ai/tai42-lint/.github/actions/lint@v<version>
  with:
    run: python # or typescript, or repo
    directory: . # the project, the folder of the lock file, or the repository's root
```

It needs Python 3.11 or later as `python3`. The `python` and `typescript` runs need no package beyond what the job
installed; the `repo` run fetches jscpd with `npx`, so it needs Node and the npm registry.

## Work on this repository

```bash
uv sync
pnpm install
python3 scripts/lint.py --run python --directory . --check false
python3 scripts/lint.py --run typescript --directory . --check false
python3 scripts/lint.py --run repo --directory . --check false
uv run --no-sync pytest
```

A change of a rule or of a tool's version is a `fix` or `feat` commit, which releases.

## Release and update from a fork

Each job does nothing until its settings exist:

| Setting                | Kind     | What it is for                                                                         |
| ---------------------- | -------- | -------------------------------------------------------------------------------------- |
| `RELEASE_PLEASE_TOKEN` | secret   | opens, merges and tags the release; contents and pull requests write here              |
| `NPM_TOKEN`            | secret   | publishes the package                                                                  |
| `TAI42_LINT_PR_TOKEN`  | secret   | opens the updates; contents, pull requests and workflows write on every consumer       |
| `LINT_CONSUMERS`       | variable | the repositories to update, one name per line, under the same owner as this repository |

The updates open when a release is published. To run them again for the latest release, start the workflow `release` of
this repository by hand.

The release pull request opens as a draft; marking it ready merges it once CI is green, where the repository allows
auto-merge and its branch protection requires the CI checks.

## License

[Apache 2.0](LICENSE)
