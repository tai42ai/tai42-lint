import json
import subprocess

import pytest
from consumer import MANIFEST, REPOSITORY, write

CONFIG = "import lint from '@tai42/lint/eslint';\n\nexport default lint(import.meta.dirname);\n"
PROGRAM = {
    "extends": "@tai42/lint/tsconfig",
    "compilerOptions": {
        "allowJs": True,
        "checkJs": True,
        "jsx": "preserve",
        "module": "NodeNext",
        "moduleResolution": "NodeNext",
        "noEmit": True,
        "target": "ES2022",
        "types": ["node"],
    },
    "include": ["**/*"],
}
# The kinds of file ESLint reads with no parser of a consumer's own, and how an import names one.
IMPORTED_AS = {"ts": "js", "tsx": "jsx", "mts": "mjs", "cts": "cjs", "js": "js", "mjs": "mjs", "cjs": "cjs"}
EXPORTS = [
    "HALF_EXTENSIONS",
    "HALF_GLOBS",
    "SCRIPT_GLOBS",
    "TEST_GLOBS",
    "TOOLING_GLOBS",
    "boundaries",
    "layers",
    "tseslint",
]


def install(root, files):
    """A consumer's folder with the package linked into it."""
    write(root, {"package.json": '{ "type": "module" }', "tsconfig.json": json.dumps(PROGRAM), **files})
    modules = root / "node_modules"
    (modules / "@tai42").mkdir(parents=True)
    (modules / "@tai42/lint").symlink_to(REPOSITORY)
    (modules / "@types").symlink_to(REPOSITORY / "node_modules/@types")
    return root


def tool(name, root, *arguments):
    return subprocess.run(
        [REPOSITORY / "node_modules/.bin" / name, *arguments], cwd=root, capture_output=True, text=True, check=False
    )


def findings(root):
    """Each finding of ESLint: the file and the rule, and the message where no rule gives it."""
    result = tool("eslint", root, ".", "--format", "json")
    assert result.stdout, result.stderr
    return {
        (file["filePath"].removeprefix(f"{root}/"), message["ruleId"] or message["message"])
        for file in json.loads(result.stdout)
        for message in file["messages"]
    }


def value_of(root, expression):
    """The value of a JavaScript expression over the package's exports."""
    source = f"import * as set from '@tai42/lint/eslint'; console.log(JSON.stringify({expression}));"
    result = subprocess.run(
        ["node", "--input-type=module", "--eval", source], cwd=root, capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


def test_the_set_finds_a_value_circle_and_a_function_over_its_ceiling_and_no_type_only_circle(tmp_path):
    lines = "\n".join(f"  console.log({number});" for number in range(81))
    root = install(
        tmp_path,
        {
            "eslint.config.js": CONFIG,
            "one.ts": "import { two } from './two.js';\n\nexport const one = (): number => two();\n",
            "two.ts": "import { one } from './one.js';\n\nexport const two = (): number => one();\n",
            "long.ts": "import type { Short } from './short.js';\n\n"
            f"export type Long = Short;\n\nexport function long(): void {{\n{lines}\n}}\n",
            "short.ts": "import type { Long } from './long.js';\n\nexport type Short = Long | string;\n",
        },
    )
    circular = {(file, rule) for file, rule in findings(root) if not file.startswith(("long", "short"))}
    assert circular == {("one.ts", "import-x/no-cycle"), ("two.ts", "import-x/no-cycle")}
    assert ("long.ts", "max-lines-per-function") in findings(root)
    assert not [
        file for file, rule in findings(root) if rule == "import-x/no-cycle" and file in ("long.ts", "short.ts")
    ]


def test_a_circle_is_found_in_every_kind_of_file_of_the_half(tmp_path):
    files = {}
    for kind, imported in IMPORTED_AS.items():
        returns = ": number" if "t" in kind else ""
        for own, other in (("one", "two"), ("two", "one")):
            files[f"{kind}/{own}.{kind}"] = (
                f"import {{ {other} }} from './{other}.{imported}';\n\nexport const {own} = (){returns} => {other}();\n"
            )
    root = install(tmp_path, {"eslint.config.js": CONFIG, **files})
    assert {file for file, rule in findings(root) if rule == "import-x/no-cycle"} == set(files)
    assert set(value_of(root, "set.HALF_EXTENSIONS")) - set(IMPORTED_AS) == {"astro"}


def test_scripts_are_read_without_a_program_and_tests_without_the_ceilings(tmp_path):
    deep = "if (a) { if (a) { if (a) { if (a) { if (a) { a(); } } } } }"
    source = f"export function f(a: () => void): void {{ {deep} }}\n"
    root = install(
        tmp_path,
        {
            "eslint.config.js": CONFIG,
            "tsconfig.json": json.dumps({**PROGRAM, "exclude": ["scripts"]}),
            "scripts/tool.mjs": "console.log(process.argv);\n",
            **dict.fromkeys(("deep.ts", "deep.test.ts", "tests/deep.ts", "e2e/deep.ts", "test-deep.ts"), source),
        },
    )
    assert {file for file, rule in findings(root) if rule == "max-depth"} == {"deep.ts"}
    assert not [file for file, _ in findings(root) if file.startswith("scripts/")]


def test_the_exports_of_the_set_and_the_root_of_its_patterns(tmp_path):
    root = install(tmp_path, {})
    assert value_of(root, "Object.keys(set).sort()") == sorted([*EXPORTS, "default"])
    assert value_of(root, "typeof set.default") == "function"
    for call in ("set.default('/the/root')", "set.layers('/the/root', [], [], [])"):
        assert set(value_of(root, f"{call}.map((block) => block.basePath)")) == {"/the/root"}


def test_layers_refuses_an_undeclared_folder_and_takes_the_loose_files_as_their_category(tmp_path):
    config = """import lint, { layers } from '@tai42/lint/eslint';

const root = import.meta.dirname;
const loose = { file: { categories: ['loose'] } };
const part = (name) => ({ element: { types: [name] } });

export default [
  ...lint(root),
  ...layers(
    root,
    ['one', 'two'].map((type) => ({ type, pattern: `src/${type}`, partialMatch: false })),
    [{ category: 'loose', pattern: 'src/*' }],
    [
      { from: part('one'), allow: [{ to: part('two') }, { to: loose }] },
      { from: loose, allow: { to: part('one') } },
    ],
    [{ from: part('two'), allow: { to: part('one') } }],
  ),
];
"""
    root = install(
        tmp_path,
        {
            "eslint.config.js": config,
            "src/loose.ts": "export const loose = 1;\n",
            "src/allowed.ts": "import { one } from './one/allowed.js';\n\nexport const own = one;\n",
            "src/refused.ts": "import { two } from './two/two.js';\n\nexport const own = two;\n",
            "src/planted/a.ts": "export const planted = 1;\n",
            "src/one/allowed.ts": "import { loose } from '../loose.js';\nimport { two } from '../two/two.js';\n\n"
            "export const one = two + loose;\n",
            "src/one/refused.ts": "import { planted } from '../planted/a.js';\n\nexport const one = planted;\n",
            "src/two/two.ts": "export const two = 2;\n",
            "src/two/refused.ts": "import { one } from '../one/allowed.js';\n\nexport const two = one;\n",
            "src/two/loose.ts": "import { loose } from '../loose.js';\n\nexport const two = loose;\n",
            "src/two/two.test.ts": "import { one } from '../one/allowed.js';\n\nexport const two = one;\n",
        },
    )
    assert findings(root) == {
        ("src/planted/a.ts", "boundaries/no-unknown-files"),
        ("src/one/refused.ts", "boundaries/dependencies"),
        ("src/refused.ts", "boundaries/dependencies"),
        ("src/two/refused.ts", "boundaries/dependencies"),
        ("src/two/loose.ts", "boundaries/dependencies"),
    }


def test_a_consumer_s_checked_configuration_finds_every_export_declared(tmp_path):
    config = f"""import lint, {{ {", ".join(EXPORTS)} }} from '@tai42/lint/eslint';
import shape from '@tai42/lint/prettier';

/** @type {{string[]}} */
export const globs = [...HALF_EXTENSIONS, ...HALF_GLOBS, ...SCRIPT_GLOBS, ...TEST_GLOBS, ...TOOLING_GLOBS];
/** @type {{number | undefined}} */
export const width = shape.printWidth;
/** @type {{typeof boundaries}} */
export const plugin = boundaries;
export default [...lint('/'), ...layers('/', [], [], []), tseslint.configs.disableTypeChecked];
"""
    result = tool("tsc", install(tmp_path, {"eslint.config.js": config}), "--noEmit")
    assert (result.returncode, result.stdout) == (0, "")


def test_the_strictness_reaches_a_program_that_extends_it(tmp_path):
    shown = json.loads(tool("tsc", install(tmp_path, {"one.ts": ""}), "--showConfig").stdout)["compilerOptions"]
    strictness = json.loads((REPOSITORY / "tsconfig.base.json").read_text())["compilerOptions"]
    assert len(strictness) == 10
    assert strictness.items() <= shown.items()


@pytest.mark.parametrize(
    ("text", "code"),
    [("export const one = (two) => [two, 'three'];\n", 0), ('export const one = two => [two, "three"]\n', 1)],
    ids=["in the shape", "out of it"],
)
def test_the_shape_reaches_a_package_that_names_it(tmp_path, text, code):
    manifest = json.dumps({"type": "module", "prettier": "@tai42/lint/prettier"})
    root = install(tmp_path, {"package.json": manifest, "one.js": text})
    assert tool("prettier", root, "--check", "one.js").returncode == code


def test_the_manifest_pins_exact_versions_and_names_what_it_ships():
    for version in {**MANIFEST["dependencies"], **MANIFEST["devDependencies"]}.values():
        assert all(part.isdigit() for part in version.split(".")), version
    packed = subprocess.run(
        ["npm", "pack", "--dry-run", "--json"], cwd=REPOSITORY, capture_output=True, text=True, check=True
    )
    assert {file["path"] for file in json.loads(packed.stdout)[0]["files"]} == {
        "LICENSE",
        "README.md",
        "eslint.d.ts",
        "eslint.js",
        "package.json",
        "prettier.d.ts",
        "prettier.js",
        "tsconfig.base.json",
    }
