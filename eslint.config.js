import js from "@eslint/js";
import tseslint from "typescript-eslint";

export default tseslint.config(
  js.configs.recommended,
  ...tseslint.configs.recommendedTypeChecked,
  {
    languageOptions: {
      parserOptions: {
        project: "./tsconfig.json",
        tsconfigRootDir: import.meta.dirname
      }
    },
    ignores: ["dist/**", "node_modules/**", "coverage/**", "eslint.config.js"]
  },
  {
    files: ["**/*.ts"],
    rules: {
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": [
        "error",
        {
          "checksVoidReturn": false
        }
      ]
    }
  },
  {
    // PK2: stdout gehört allein dem MCP-Protokoll.
    files: ["src/**/*.ts"],
    rules: {
      "no-console": ["error", { allow: ["error", "warn"] }],
      "no-restricted-properties": ["error", { object: "process", property: "stdout" }]
    }
  },
  {
    files: ["src/**/*.ts"],
    ignores: ["src/sdk/adapter.ts"],
    rules: {
      "no-restricted-imports": ["error", {
        patterns: [{ regex: "@modelcontextprotocol" }]
      }],
      "no-restricted-syntax": ["error",
        ...["ImportExpression", "CallExpression[callee.name='require']",
          "CallExpression[callee.object.name='require'][callee.property.name='resolve']", "TSImportType",
          "TSImportEqualsDeclaration", "NewExpression[callee.name='URL']"
        ].flatMap((loader) => [
          `${loader} Literal[value=/@modelcontextprotocol/]`,
          `${loader} TemplateElement[value.cooked=/@modelcontextprotocol/]`
        ])
      ]
    }
  },
  {
    files: ["tests/**/*.ts"],
    rules: {
      "@typescript-eslint/no-non-null-assertion": "off"
    }
  }
);
