import js from '@eslint/js';
import ts from 'typescript-eslint';
import vue from 'eslint-plugin-vue';
import globals from 'globals';
export default ts.config(
  { ignores: ['**/node_modules/**'] },
  { files: ['src/frontend/src/**/*.{ts,tsx,vue}', 'src/frontend/frontend-entry.ts', 'src/astrophoto_plugin/**/*.{ts,tsx,vue}', 'src/astrophoto_software/**/*.{ts,tsx,vue}'],
    extends: [js.configs.recommended, ...ts.configs.recommended],
    languageOptions: { globals: globals.browser },
    rules: { '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_' }] },
  },
  ...vue.configs['flat/essential'],
  { files: ['**/*.vue'], languageOptions: { parserOptions: { parser: ts.parser } } },
  { files: ['**/*.tsx'], rules: { 'vue/multi-word-component-names': 'off' } },
  { files: ['src/frontend/src/vendor/**/*.ts', 'src/frontend/src/vendor/**/*.vue'], rules: { '@typescript-eslint/no-unused-vars': 'off' } },
);
