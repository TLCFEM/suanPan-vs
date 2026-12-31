"""Utilities to call the suanPan executable for analyses.

The runners write an input file into a dedicated per-analysis folder
(the "analysis folder") and invoke the executable with its command line
interface:

    suanPan [-vb] [-np] [-nc] [-nu] [-f INPUT_FILE] [-o OUTPUT_FILE]

which mirrors ``Toolbox/argument.cpp``.  Customisable folders make batch
and parallel runs straightforward: every analysis gets its own working
directory, so HDF5 recorders and output files never collide.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from suanpan.model import Model

__all__ = ["ExecutionOptions", "RunResult", "Runner"]

#: default executable name, as built by the CMake project
DEFAULT_EXECUTABLE = "suanPan"


@dataclass
class ExecutionOptions:
    """Options mirroring the ``suanPan`` command line switches."""

    #: path of the input file, relative to the run folder if not absolute
    input_file: str = "model.supan"
    #: redirect terminal output to a file inside the run folder
    output_file: str | None = None
    #: -np, suppress (most) terminal output
    no_print: bool = False
    #: -nc, suppress colored output
    no_color: bool = False
    #: -nu, skip the new version check
    no_update: bool = True
    #: -vb, very verbose output
    verbose: bool = False
    #: optional extra arguments appended verbatim
    extra_args: list[str] = field(default_factory=list)

    def paths(self, folder: Path) -> tuple[Path, Path | None]:
        """Resolve input and output against the same analysis directory."""
        input_path = folder / self.input_file
        output_path = folder / self.output_file if self.output_file else None
        if output_path and input_path.resolve() == output_path.resolve():
            raise ValueError("input and output must use different files")
        return input_path, output_path

    def to_args(self, folder: Path) -> list[str]:
        input_path, output_path = self.paths(folder)
        args = ["-f", str(input_path)]
        if output_path:
            args += ["-o", str(output_path)]
        if self.no_print:
            args.append("-np")
        if self.no_color:
            args.append("-nc")
        if self.no_update:
            args.append("-nu")
        if self.verbose:
            args.append("-vb")
        args += list(self.extra_args)
        return args


@dataclass
class RunResult:
    """Outcome of one analysis run."""

    folder: Path
    input_file: Path
    returncode: int
    stdout: str
    stderr: str
    command: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class Runner:
    """Build analysis folders, write input files and run the executable.

    ``executable`` resolves in order to: an explicit path, ``SUANPAN_EXE``
    in the environment or the ``suanPan`` binary found on ``PATH``.
    """

    def __init__(
        self,
        executable: str | os.PathLike | None = None,
        work_root: str | os.PathLike = "suanpan-runs",
        timeout: float | None = None,
    ) -> None:
        self.executable = self._resolve_executable(executable)
        if os.path.dirname(self.executable):
            self.executable = os.path.abspath(self.executable)
        self.work_root = Path(work_root).absolute()
        self.timeout = timeout

    # ------------------------------------------------------------------ #
    @staticmethod
    def _resolve_executable(executable: str | os.PathLike | None) -> str:
        if executable is not None:
            return os.fspath(executable)
        env = os.environ.get("SUANPAN_EXE")
        if env:
            return env
        found = shutil.which(DEFAULT_EXECUTABLE)
        if found:
            return found
        # fall back to the bare name -- subprocess will surface the error
        return DEFAULT_EXECUTABLE

    def prepare(
        self,
        model: Model | str,
        folder: str | os.PathLike,
        options: ExecutionOptions | None = None,
    ) -> Path:
        """Create the analysis folder and write the input file.

        ``model`` accepts a :class:`Model` or raw input file text.
        """
        folder = self.work_root / folder
        input_path, output_path = (options or ExecutionOptions()).paths(folder)
        text = model.export_text() if isinstance(model, Model) else str(model)
        folder.mkdir(parents=True)
        try:
            input_path.parent.mkdir(parents=True, exist_ok=True)
            if output_path:
                output_path.parent.mkdir(parents=True, exist_ok=True)
            with input_path.open("x", encoding="utf-8") as stream:
                stream.write(text)
        except Exception:
            # We own only the new analysis directory, never external inputs.
            shutil.rmtree(folder)
            raise
        return input_path

    def command_line(
        self, input_path: Path, options: ExecutionOptions, *, folder: Path | None = None
    ) -> list[str]:
        if folder is None:
            folder = input_path.parent
            name = Path(options.input_file)
            if not name.is_absolute():
                for _ in name.parts[1:]:
                    folder = folder.parent
        return [self.executable, *options.to_args(folder)]

    def run(
        self,
        model: Model | str,
        folder: str | os.PathLike,
        options: ExecutionOptions | None = None,
        cleanup: bool = False,
    ) -> RunResult:
        """Run one analysis in ``folder``.

        ``cleanup=True`` removes the folder entirely afterwards; use
        with care when recorders write results into it.
        """
        options = options or ExecutionOptions()
        folder = self.work_root / folder
        input_path = self.prepare(model, folder, options)
        try:
            argv = self.command_line(input_path, options, folder=folder)
            completed = subprocess.run(
                argv,
                cwd=folder,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        finally:
            if cleanup:
                shutil.rmtree(folder)
        return RunResult(
            folder=folder,
            input_file=input_path,
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            command=argv,
        )

    def run_many(
        self,
        jobs: list[tuple[Model | str, str | os.PathLike]],
        options: ExecutionOptions | None = None,
        parallel: int | None = None,
        cleanup: bool = False,
    ) -> list[RunResult]:
        """Run a batch of ``(model, folder)`` jobs, optionally in parallel.

        Returns results in the order of ``jobs``.
        """
        if not jobs:
            return []
        workers = min(len(jobs), parallel or os.cpu_count() or 1)
        if workers < 1:
            raise ValueError("parallel must be non-negative")

        def execute(job: tuple[Model | str, str | os.PathLike]) -> RunResult:
            return self.run(*job, options=options, cleanup=cleanup)

        if workers == 1:
            return [execute(job) for job in jobs]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(execute, jobs))
