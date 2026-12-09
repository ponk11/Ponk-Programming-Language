# Ponk Programming Language

Ponk is an indentation-based programming language with readable, English-inspired
statements. It is designed to let you express familiar programming concepts in
plain-looking phrases, while keeping a defined grammar that a compiler can
check—Ponk is not an AI that interprets arbitrary English instructions.

The compiler can check Ponk programs and generate Python, C++20, Java, or
HTML/JavaScript. You can run programs locally through the Python target without
installing Ponk as a package. This repository is an early, runnable compiler
foundation; features in the broader language vision such as engine integrations,
networking, declarative UI, blueprints, and deterministic memory pools are not
implemented yet.

## Try Ponk in your browser

You need Python 3.11 or newer. From the repository root, start the local
playground:

```sh
python -m src.cli serve
```

Open **http://127.0.0.1:8000** in your browser. The local studio includes a
file list, editor, and console. Create, rename, delete, and switch between
`.plain` files; the project is saved in that browser's local storage. Click
**Run project** (or press Ctrl+Enter / Cmd+Enter) to compile and run all the
files together. Functions and variables are shared across project files, and
diagnostics identify the file and line. Stop the server with Ctrl+C in the
terminal. The studio binds only to your own computer and does not require
installing a package or starting a separate web framework.

To use a different local port:

```sh
python -m src.cli serve --port 8080
```

Then visit http://127.0.0.1:8080. The browser playground currently runs programs
using the Python target.

You can still use the compiler directly from the terminal to check or run a
source file without opening the playground:

```sh
python -m src.cli check examples/ai_and_data.plain
python -m src.cli run examples/ai_and_data.plain
```

To use the shorter `plain` command instead, install the project in editable
mode from the repository root:

```sh
python -m pip install -e .
plain check examples/ai_and_data.plain
plain run examples/ai_and_data.plain
```

## A small Ponk program

The following is the complete content of
[`examples/ai_and_data.plain`](examples/ai_and_data.plain):

```text
To add bonus from total (whole number) and bonus (whole number):
  Give back total plus bonus
Let score be 0
Repeat with index from 1 to 5:
  Add index to score
Set score to add bonus from score and 5
Show "Total score: {score}"
```

Here is what each part does:

- `To add bonus ...:` defines a function. Its two inputs are whole numbers, and
  `Give back` returns their sum.
- `Let score be 0.` creates a variable. `Add index to score.` updates it as the
  loop runs.
- `Repeat with index from 1 to 5:` runs once for each number from 1 through 5
  (the ending value is included). The indented lines form the loop body.
- `Set score to ...` calls the function and stores its result.
- `Show` prints text. `{score}` inserts the current value of the variable into
  the string.

## How Ponk code is organized

Ponk programs are made of statements, expressions, and indented blocks. A
statement can create or update a variable, display a value, or control the
program. Expressions combine numbers, text, lists, variables, function calls,
and operators. A block belongs to a header such as `If`, `While`, `Repeat with`,
`For each`, or `To` (a function).

Indentation marks which statements belong to a block. Use a consistent indent
for each nesting level; it can be spaces or tabs and does not have to be four
spaces. Periods are optional on recognized statements. For example, both forms
below are valid:

```text
Let count be 3
Show count
```

```text
Let count be 3.
Show count.
```

Ponk also accepts a few common conversational alternatives, such as
`Please display count`, `Increase count by 1`, and
`When count is at least 3:`. This is still a defined grammar, not unrestricted
English translation: unsupported instructions need to be rewritten using a
supported Ponk statement.

The compiler checks that names are defined, functions and loop control are used
in valid places, and expressions follow Ponk's grammar. Invalid code is
reported in the browser console or terminal with a line number and a
suggestion where available.

## What this version can do

The current compiler supports:

- Variables, assignment, and arithmetic (`plus`, `minus`, `times`, `divided by`,
  `modulo`, and powers).
- Comparisons, Boolean `and`/`or`/`not`, and conditional branches.
- Text strings, `{name}` interpolation, lists, and one-based list indexing.
- Output with `Show`.
- `While`, counted/range loops, collection loops, and `Stop loop` /
  `Skip to next item`.
- Named functions, parameters, return values, and basic declared parameter
  types.
- Code generation to Python, C++20, Java, and a standalone HTML/JavaScript
  page.

This is an early language implementation, not a replacement for the complete
Python or Java ecosystems. It does not yet support all of their language
features or standard libraries—for example, classes and object-oriented
programming, imports and packages, exceptions, asynchronous/concurrent
programming, or broad file and network APIs. Generated Python, C++, and Java
output is limited to the Ponk features listed above. Reaching or exceeding
Python/Java capability requires adding and testing those features incrementally;
the compiler cannot safely or accurately run arbitrary Python or Java pasted
into a Ponk program.

## Build for other targets

`build` writes generated source files to `dist` by default. Choose a target with
`--target`:

```sh
python -m src.cli build examples/ai_and_data.plain --target python -o dist
python -m src.cli build examples/ai_and_data.plain --target cpp -o dist
python -m src.cli build examples/ai_and_data.plain --target java -o dist
python -m src.cli build examples/fullstack_dashboard.plain --target web -o dist
```

The web target creates a standalone HTML file; it is not run in the terminal.
For native C++ or Java output, add `--release` to compile it (requires `g++`
with C++20 support or `javac`). `run --target cpp` and `run --target java` also
require their respective compilers. The default `run` target is Python.

## Run the tests

The automated tests use Python's standard-library `unittest` runner:

```sh
python -m unittest discover -s tests -v
```
