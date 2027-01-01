import lint from './eslint.js';

const root = import.meta.dirname;

export default [
  ...lint(root),
  // ESLint reads no .gitignore, and packages of the Python environment carry JavaScript.
  { basePath: root, ignores: ['.venv'] },
];
