# Ponk local studio guide

The Ponk Studio is a small editor that runs on your own computer. It does not
send your code to an AI service or require a separate web framework.

## 1. Start the studio

From the repository folder, open a terminal and run:

```sh
python -m src.cli serve
```

Open **http://127.0.0.1:8000** in your browser. To use another port, for example
8080, run `python -m src.cli serve --port 8080` and open
**http://127.0.0.1:8080**. Keep the terminal open while using the studio. Press
Ctrl+C in that terminal when you are finished.

## 2. Create projects and add files

- Use the **Project** selector to switch between projects. **New project**
  creates a separate workspace; **Rename** and **Delete** manage the selected
  project. The last project cannot be deleted.
- The **Files** list shows the source files in the selected project. Use **+**
  to create a file, **Import files** to add one or more `.ponk` files from your
  computer, **Rename** to rename the selected file, and **Delete** to remove it.
- Each `.ponk` file is a project module. A file can use another project file by
  adding a declaration such as `Use helpers` near the top of `main.ponk`, when
  the project also contains `helpers.ponk`. `Import helpers` is an alternative.
  Functions in project files are available to the project.
- Projects are saved in this browser's local storage, not automatically in the
  repository. Use **Export** to download a `.ponkproj.json` backup containing
  the project name and all its files. Use the project **Import** button to
  restore that backup in this or another browser. Existing projects are kept;
  an imported project with a duplicate name gets a new name.
- Start a comment line with `***`. It is ignored by the compiler.

## 3. Read the live code helper

As you type, the live helper checks the project for parser and name errors. It
reports suggestions without running the program. A green **Looks good** means
the current source passed these compiler checks; it does not guarantee that the
program does what you intended. For example, the helper can find a name that
has not been declared, but it cannot infer a missing feature from arbitrary
English prose.

Ponk uses an explicit, English-inspired grammar rather than an unrestricted
English-to-code AI. Use supported forms such as:

```text
Let score be 0
Add 1 to score
If score is greater than 0:
    Show "Score: {score}"
```

Indent the statements inside a block. Helpful alternatives include `Please
display score`, `Increase score by 1`, `When score is at least 1:`, and
`Show me score`. If a sentence is not supported, the helper explains that
instead of guessing what code it should mean.

## 4. Run, preview, and debug

- **Run program** compiles and runs all files in the project with the Python
  target. Output and runtime/compiler messages appear in the console below the
  editor.
- **Preview website** compiles only the file currently open in the editor for
  the web target and shows it in the preview panel. It is useful for simple
  websites and the supported click/game examples. Switching to another file
  clears the old preview so it cannot be mistaken for the newly selected file.
- Use **Show preview / Hide preview** to expand or collapse the website preview
  without rebuilding it. **Show debugger / Hide debugger** and **Show console /
  Hide console** control the other workspace panels independently.
- **Debug** records execution steps. Use **Back**, **Step**, and **Continue**
  to move through the whole project's trace. The editor highlights the current
  source line, and the variable panel shows values captured at that step.
- The console shows output for the selected file. Switch files to see each
  file's output from the latest project run. **Copy output** copies the visible
  console text; **Clear** clears it.

The local server accepts requests only from its loopback address. Programs run
with a short time limit, so an infinite loop is stopped rather than left
running indefinitely.
