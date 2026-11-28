"""Starter projects in many languages (each gets a runnable hello-world and, where cheap, a test)."""
import re

TEMPLATES = {
    "python": {"main.py": 'def greet(name: str) -> str:\n    return f"Hello, {{name}}!"\n\n\nif __name__ == "__main__":\n    print(greet("World"))\n',
               "tests/test_main.py": 'import unittest\n\nfrom main import greet\n\n\nclass GreetTests(unittest.TestCase):\n    def test_greet(self):\n        self.assertEqual(greet("Vidhyut"), "Hello, Vidhyut!")\n\n\nif __name__ == "__main__":\n    unittest.main()\n',
               "requirements.txt": "", "README.md": "# {name}\n\nRun: `python main.py`   Test: `python -m unittest discover -s tests`\n"},
    "javascript": {"index.js": 'function greet(name) {{\n  return `Hello, ${{name}}!`;\n}}\nmodule.exports = {{ greet }};\nif (require.main === module) console.log(greet("World"));\n',
                   "index.test.js": 'const test = require("node:test");\nconst assert = require("node:assert");\nconst {{ greet }} = require("./index");\ntest("greet", () => assert.strictEqual(greet("Vidhyut"), "Hello, Vidhyut!"));\n',
                   "package.json": '{{\n  "name": "{slug}",\n  "version": "1.0.0",\n  "main": "index.js",\n  "scripts": {{ "test": "node --test" }}\n}}\n',
                   "README.md": "# {name}\n\nRun: `node index.js`   Test: `node --test`\n"},
    "typescript": {"src/index.ts": 'export function greet(name: string): string {{\n  return `Hello, ${{name}}!`;\n}}\n',
                   "tsconfig.json": '{{\n  "compilerOptions": {{ "target": "ES2020", "module": "commonjs", "strict": true, "outDir": "dist" }},\n  "include": ["src"]\n}}\n',
                   "package.json": '{{\n  "name": "{slug}",\n  "version": "1.0.0",\n  "scripts": {{ "build": "tsc" }}\n}}\n'},
    "c": {"main.c": '#include <stdio.h>\n\nint main(void) {{\n    printf("Hello, World!\\n");\n    return 0;\n}}\n',
          "README.md": "# {name}\n\nBuild: `gcc main.c -o app`\n"},
    "cpp": {"main.cpp": '#include <iostream>\n\nint main() {{\n    std::cout << "Hello, World!" << std::endl;\n    return 0;\n}}\n',
            "README.md": "# {name}\n\nBuild: `g++ main.cpp -o app`\n"},
    "go": {"main.go": 'package main\n\nimport "fmt"\n\nfunc Greet(name string) string {{\n\treturn "Hello, " + name + "!"\n}}\n\nfunc main() {{\n\tfmt.Println(Greet("World"))\n}}\n',
           "main_test.go": 'package main\n\nimport "testing"\n\nfunc TestGreet(t *testing.T) {{\n\tif Greet("Vidhyut") != "Hello, Vidhyut!" {{\n\t\tt.Fatal("unexpected greeting")\n\t}}\n}}\n',
           "go.mod": "module {slug}\n\ngo 1.21\n"},
    "rust": {"src/main.rs": 'fn greet(name: &str) -> String {{\n    format!("Hello, {{}}!", name)\n}}\n\nfn main() {{\n    println!("{{}}", greet("World"));\n}}\n\n#[cfg(test)]\nmod tests {{\n    use super::*;\n    #[test]\n    fn greets() {{\n        assert_eq!(greet("Vidhyut"), "Hello, Vidhyut!");\n    }}\n}}\n',
             "Cargo.toml": '[package]\nname = "{slug}"\nversion = "0.1.0"\nedition = "2021"\n'},
    "java": {"src/Main.java": 'public class Main {{\n    public static void main(String[] args) {{\n        System.out.println("Hello, World!");\n    }}\n}}\n',
             "README.md": "# {name}\n\nBuild: `javac src/Main.java`  Run: `java -cp src Main`\n"},
    "html": {"index.html": '<!DOCTYPE html>\n<html lang="en">\n<head>\n  <meta charset="utf-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1">\n  <title>{name}</title>\n  <link rel="stylesheet" href="style.css">\n</head>\n<body>\n  <h1>{name}</h1>\n  <script src="app.js"></script>\n</body>\n</html>\n',
             "style.css": "body {{ font-family: sans-serif; margin: 2rem; }}\n", "app.js": 'console.log("{name} ready");\n'},
    "php": {"index.php": '<?php\nfunction greet(string $name): string {{\n    return "Hello, $name!";\n}}\n\necho greet("World") . PHP_EOL;\n'},
    "ruby": {"main.rb": 'def greet(name)\n  "Hello, #{{name}}!"\nend\n\nputs greet("World")\n'},
    "bash": {"main.sh": '#!/usr/bin/env bash\nset -euo pipefail\n\necho "Hello, World!"\n'},
}
ALIASES = {"py": "python", "js": "javascript", "node": "javascript", "ts": "typescript", "c++": "cpp", "golang": "go",
           "rs": "rust", "sh": "bash", "shell": "bash", "web": "html", "website": "html"}


def languages_available():
    return sorted(TEMPLATES)


def files_for(language: str, name: str):
    """Returns (files dict {relative path: content}, folder name) or (None, error text)."""
    lang = ALIASES.get((language or "").lower().strip(), (language or "").lower().strip())
    if lang not in TEMPLATES:
        return None, f"No starter template for '{language}'. Available: {', '.join(languages_available())}. " \
                     "(For any other language, just create the files with dev_apply_changes.)"
    slug = re.sub(r"[^a-z0-9_-]+", "-", (name or "project").lower()).strip("-") or "project"
    return ({f"{slug}/{path}": body.format(name=name or slug, slug=slug) for path, body in TEMPLATES[lang].items()}, slug)
