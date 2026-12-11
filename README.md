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
project manager, multi-file editor, live code helper, console, website preview,
and a step-through variable inspector. Create, rename, delete, and switch
projects; create files or import multiple `.ponk` files into the selected
project. Projects are saved in that browser's local storage. Use **Export** to
download a portable `.ponkproj.json` backup and **Import** to bring it back.
Choose **Run program** to run all files in the active project, **Preview
website** to render only the file open in the editor, or **Debug** to record
execution steps for the project. Changing the selected file clears its previous
website preview. Step and Back move through the trace and highlight the
matching source line. Use the Show/Hide preview, debugger, and console controls
to collapse those panels independently. The live helper checks syntax and
names as you type and includes suggestions for problems. Use `***` at the start
of a line for a comment. Project files can be treated as modules: add a matching
file such as `helpers.ponk` and write `Use helpers` in the file that depends on
it. Functions and variables are shared across project files, and diagnostics
identify the file and line. Stop the server with Ctrl+C in the terminal. The
studio binds only to your own computer and does not require installing a
package or starting a separate web framework. For a step-by-step tour, see the
[local studio guide](STUDIO_GUIDE.md).

To use a different local port:

```sh
python -m src.cli serve --port 8080
```

Then visit http://127.0.0.1:8080. The browser playground runs projects using
the Python target for **Run program**. **Preview website** compiles the active
file using the HTML/JavaScript target and displays its result inside the studio.
The web target supports a simple click action for interactive projects; see
[`examples/click_game.ponk`](examples/click_game.ponk) and
[`examples/tic_tac_toe.ponk`](examples/tic_tac_toe.ponk).

You can still use the compiler directly from the terminal to check or run a
source file without opening the playground:

```sh
python -m src.cli check examples/ai_and_data.ponk
python -m src.cli run examples/ai_and_data.ponk
```

To use the shorter `plain` command instead, install the project in editable
mode from the repository root:

```sh
python -m pip install -e .
plain check examples/ai_and_data.ponk
plain run examples/ai_and_data.ponk
```

## A small Ponk program

The following is the complete content of
[`examples/ai_and_data.ponk`](examples/ai_and_data.ponk):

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
`When count is at least 3:`. Assignments may use `Set count equal to 3`, and
comparisons include phrases such as `is greater than or equal to`. You can call
an action with natural arguments, for example `Show add values from left and
right`, or ask for output with `Show me count`. This is still a defined grammar,
not unrestricted English translation: unsupported instructions need to be
rewritten using a supported Ponk statement.

The compiler checks that names are defined, functions and loop control are used
in valid places, and expressions follow Ponk's grammar. Invalid code is
reported in the browser console or terminal with a line number and a
suggestion where available. Ponk recognizes a growing set of natural-language
phrases, but it does not use a remote AI model and cannot turn arbitrary prose
into unambiguous executable code. Unsupported wording is reported rather than
silently guessed.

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
python -m src.cli build examples/ai_and_data.ponk --target python -o dist
python -m src.cli build examples/ai_and_data.ponk --target cpp -o dist
python -m src.cli build examples/ai_and_data.ponk --target java -o dist
python -m src.cli build examples/fullstack_dashboard.ponk --target web -o dist
```

The web target creates a standalone HTML file; it is not run in the terminal.
For native C++ or Java output, add `--release` to compile it (requires `g++`
with C++20 support or `javac`). `run --target cpp` and `run --target java` also
require their respective compilers. The default `run` target is Python.

For a small Ponk-authored website, build the included example and open the
generated HTML file in a browser:

```sh
python -m src.cli build examples/basic_website.ponk --target web -o dist
```

In the web target, each `Show` statement renders a line of text on the page;
the first line is styled as its heading. In the studio, paste the click-game
or Tic Tac Toe example into a `.ponk` file and choose **Preview website** to
play it. Tic Tac Toe uses a nine-item list, one-based list-cell assignment,
`Render ... as a game board`, and `On board cell click run ...`.

## Run the tests

The automated tests use Python's standard-library `unittest` runner:

```sh
python -m unittest discover -s tests -v
```
