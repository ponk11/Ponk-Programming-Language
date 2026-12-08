"""Command-line interface for checking, building, and running Ponk files."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from src import codegen_cpp, codegen_java, codegen_python, codegen_web
from src.lexer_parser import ParseError, parse
from src.playground import serve
from src.semantic_analyzer import analyze

GENERATORS = {
    "python": (codegen_python.generate, ".py"),
    "cpp": (codegen_cpp.generate, ".cpp"),
    "java": (codegen_java.generate, ".java"),
    "web": (codegen_web.generate, ".html"),
}


def _compile_source(source: str, target: str, filename: str) -> str:
    try:
        program = parse(source)
    except ParseError as error:
        raise ValueError(str(error)) from error
    diagnostics = analyze(program, source, target)
    if diagnostics:
        raise ValueError("\n".join(diagnostic.format() for diagnostic in diagnostics))
    return GENERATORS[target][0](program)


def _run_compiler(command: list[str], cwd: Path, label: str) -> None:
    try:
        result = subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)
    except FileNotFoundError as error:
        raise ValueError(f"{label} is not installed; install it or build without --release.") from error
    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        raise ValueError(f"{label} could not build the generated program:\n{details}")


def _build(source_path: Path, target: str, output: Path, release: bool) -> Path:
    source = source_path.read_text(encoding="utf-8")
    generated = _compile_source(source, target, str(source_path))
    output.mkdir(parents=True, exist_ok=True)
    suffix = GENERATORS[target][1]
    emitted_path = output / ("Main" + suffix if target == "java" else source_path.stem + suffix)
    emitted_path.write_text(generated, encoding="utf-8")
    if release and target == "cpp":
        executable = output / source_path.stem
        _run_compiler(["g++", "-O3", "-std=c++20", str(emitted_path), "-o", str(executable)], output, "g++")
        return executable
    if release and target == "java":
        _run_compiler(["javac", str(emitted_path)], output, "javac")
        return output / "Main.class"
    return emitted_path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="plain", description="Compile and run the Ponk natural-language language.")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="parse and analyze a source file")
    check.add_argument("file", type=Path)
    check.add_argument("--target", choices=GENERATORS, default="python")
    build = commands.add_parser("build", help="generate target source files")
    build.add_argument("file", type=Path)
    build.add_argument("--target", choices=GENERATORS, required=True)
    build.add_argument("--release", action="store_true", help="compile native C++ or Java output")
    build.add_argument("-o", "--output", type=Path, default=Path("dist"))
    run = commands.add_parser("run", help="execute a Ponk program")
    run.add_argument("file", type=Path)
    run.add_argument("--target", choices=GENERATORS, default="python")
    playground = commands.add_parser("serve", help="start the local browser playground")
    playground.add_argument("--port", type=int, default=8000)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "serve":
            serve(args.port)
            return 0
        if not args.file.is_file():
            raise ValueError(f"Source file does not exist: {args.file}")
        if args.command == "check":
            source = args.file.read_text(encoding="utf-8")
            _compile_source(source, args.target, str(args.file))
            print(f"{args.file}: no errors")
            return 0
        if args.command == "build":
            artifact = _build(args.file, args.target, args.output, args.release)
            print(f"Built {artifact}")
            return 0
        if args.command == "run":
            if args.target == "web":
                raise ValueError("The web target produces an HTML file and cannot run in this terminal. Use 'plain build --target web'.")
            with tempfile.TemporaryDirectory(prefix="ponk-") as directory:
                artifact = _build(args.file, args.target, Path(directory), args.target in {"cpp", "java"})
                if args.target == "python":
                    command = [sys.executable, str(artifact)]
                elif args.target == "cpp":
                    command = [str(artifact)]
                else:
                    command = ["java", "-cp", str(artifact.parent), "Main"]
                result = subprocess.run(command, check=False)
                return result.returncode
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
