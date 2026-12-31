"""Tests of the runner: executable resolution, argument mapping, folder
preparation and batch runs (with a fake executable)."""

import os
import stat

import pytest

from suanpan.model import Model
from suanpan.runner import DEFAULT_EXECUTABLE, ExecutionOptions, Runner


class TestExecutionOptions:
    def test_defaults(self, tmp_path):
        args = ExecutionOptions().to_args(tmp_path)
        assert args == ["-f", str(tmp_path / "model.supan"), "-nu"]

    def test_switches(self, tmp_path):
        options = ExecutionOptions(
            input_file="m.supan",
            output_file="out.txt",
            no_print=True,
            no_color=True,
            no_update=False,
            verbose=True,
            extra_args=["--custom"],
        )
        assert options.to_args(tmp_path) == [
            "-f",
            str(tmp_path / "m.supan"),
            "-o",
            str(tmp_path / "out.txt"),
            "-np",
            "-nc",
            "-vb",
            "--custom",
        ]

    def test_absolute_paths_kept(self, tmp_path):
        infile = tmp_path / "abs.supan"
        outfile = tmp_path / "abs.txt"
        args = ExecutionOptions(
            input_file=str(infile), output_file=str(outfile)
        ).to_args(tmp_path)
        assert args[:4] == ["-f", str(infile), "-o", str(outfile)]


class TestResolution:
    def test_explicit_path(self):
        assert Runner._resolve_executable("/opt/sp/suanPan") == "/opt/sp/suanPan"

    def test_env_override(self, monkeypatch):
        monkeypatch.setenv("SUANPAN_EXE", "/env/path/suanPan")
        assert Runner._resolve_executable(None) == "/env/path/suanPan"
        # an explicit path wins over the environment
        assert Runner._resolve_executable("/explicit") == "/explicit"

    def test_env_cleared_falls_back(self, monkeypatch):
        monkeypatch.delenv("SUANPAN_EXE", raising=False)
        monkeypatch.setattr("shutil.which", lambda name: None)
        assert Runner._resolve_executable(None) == DEFAULT_EXECUTABLE

    def test_which_hit(self, monkeypatch):
        monkeypatch.delenv("SUANPAN_EXE", raising=False)
        monkeypatch.setattr("shutil.which", lambda name: f"/bin/{name}")
        assert Runner._resolve_executable(None) == f"/bin/{DEFAULT_EXECUTABLE}"


def _fake_exe(tmp_path, script: str) -> str:
    path = tmp_path / "fake-suanpan.sh"
    path.write_text(script)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


class TestRunner:
    def test_prepare_writes_input(self, tmp_path):
        runner = Runner(executable="true", work_root=tmp_path / "runs")
        input_path = runner.prepare("node 1 0 0", tmp_path / "case1")
        assert input_path.read_text() == "node 1 0 0"
        assert (tmp_path / "case1" / "model.supan").exists()

    def test_prepare_rejects_existing(self, tmp_path):
        runner = Runner(executable="true")
        runner.prepare("node 1 0 0", tmp_path / "case")
        with pytest.raises(FileExistsError):
            runner.prepare("node 1 0 0", tmp_path / "case")

    def test_prepare_from_model(self, tmp_path):
        runner = Runner(executable="true")
        model = Model(title="t")
        input_path = runner.prepare(model, tmp_path / "case")
        assert input_path.read_text() == "# t\n"

    def test_prepare_custom_input_name(self, tmp_path):
        runner = Runner(executable="true")
        input_path = runner.prepare(
            "node 1 0 0",
            tmp_path / "case",
            ExecutionOptions(input_file="custom.sup"),
        )
        assert input_path.name == "custom.sup"
        assert input_path.read_text() == "node 1 0 0"

    def test_run_fake(self, tmp_path):
        script = (
            "#!/bin/sh\n"
            "# the input file arrives via -f\n"
            'input=""\n'
            "while [ $# -gt 0 ]; do\n"
            '  if [ "$1" = "-f" ]; then input="$2"; fi\n'
            "  shift\n"
            "done\n"
            'echo "ran $input"\n'
            'grep -q "step Static 1" "$input" || exit 1\n'
        )
        runner = Runner(
            executable=_fake_exe(tmp_path, script), work_root=tmp_path / "runs"
        )
        model = Model()
        model.add(__import__("suanpan.step", fromlist=["StaticStep"]).StaticStep(tag=1))
        result = runner.run(model, tmp_path / "case")
        assert result.ok
        assert result.returncode == 0
        assert "ran" in result.stdout
        assert result.folder == tmp_path / "case"
        assert result.command[0] == runner.executable

    def test_run_failure_code(self, tmp_path):
        script = "#!/bin/sh\necho oops >&2\nexit 3\n"
        runner = Runner(
            executable=_fake_exe(tmp_path, script), work_root=tmp_path / "runs"
        )
        result = runner.run("node 1 0 0", tmp_path / "case")
        assert not result.ok
        assert result.returncode == 3
        assert "oops" in result.stderr

    def test_run_cleanup(self, tmp_path):
        runner = Runner(executable="true", work_root=tmp_path / "runs")
        result = runner.run("node 1 0 0", tmp_path / "case", cleanup=True)
        assert result.ok
        assert not result.folder.exists()

    def test_run_uses_cwd(self, tmp_path):
        # the subprocess runs inside the analysis folder
        script = "#!/bin/sh\npwd\n"
        runner = Runner(
            executable=_fake_exe(tmp_path, script), work_root=tmp_path / "runs"
        )
        result = runner.run("node 1 0 0", tmp_path / "case")
        assert os.path.realpath(result.stdout.strip()) == os.path.realpath(
            tmp_path / "case"
        )

    def test_run_many_empty(self, tmp_path):
        runner = Runner(executable="true", work_root=tmp_path / "runs")
        assert runner.run_many([]) == []

    def test_run_many_models(self, tmp_path):
        runner = Runner(executable="true", work_root=tmp_path / "runs")
        jobs = [(Model(title=f"m{index}"), tmp_path / f"case{index}") for index in range(3)]
        results = runner.run_many(jobs, parallel=2)
        assert [result.folder.name for result in results] == [
            "case0",
            "case1",
            "case2",
        ]
        for index, result in enumerate(results):
            assert result.ok
            assert result.input_file.read_text() == f"# m{index}\n"

    def test_run_many_order(self, tmp_path):
        script = "#!/bin/sh\nexit 0\n"
        runner = Runner(
            executable=_fake_exe(tmp_path, script), work_root=tmp_path / "runs"
        )
        jobs = [("node 1 0 0", tmp_path / f"case{i}") for i in range(4)]
        results = runner.run_many(jobs, parallel=2)
        assert [r.folder.name for r in results] == [f"case{i}" for i in range(4)]
        assert all(r.ok for r in results)

    def test_command_line(self, tmp_path):
        runner = Runner(executable="suanPan")
        options = ExecutionOptions()
        argv = runner.command_line(tmp_path / "model.supan", options)
        assert argv[0] == "suanPan"
        assert argv[1:3] == ["-f", str(tmp_path / "model.supan")]

    def test_relative_folder_under_work_root(self, tmp_path, monkeypatch):
        # relative folders are resolved under work_root, not the cwd
        (tmp_path / "cwd").mkdir()
        monkeypatch.chdir(tmp_path / "cwd")
        runner = Runner(executable="true", work_root=tmp_path / "runs")
        result = runner.run("node 1 0 0", "case")
        assert result.folder == tmp_path / "runs" / "case"
        assert result.ok

    def test_subprocess_missing_executable(self, tmp_path):
        runner = Runner(executable=str(tmp_path / "no-such-binary"))
        with pytest.raises(FileNotFoundError):
            runner.run("node 1 0 0", tmp_path / "case")

    def test_external_input_cleanup_preserves_parent(self, tmp_path):
        external = tmp_path / "external"
        external.mkdir()
        marker = external / "keep"
        marker.touch()
        options = ExecutionOptions(input_file=str(external / "input.sup"))
        runner = Runner(executable="true", work_root=tmp_path)
        result = runner.run("reset", "case", options, cleanup=True)
        assert marker.exists()
        assert result.input_file.read_text() == "reset"
        assert not (tmp_path / "case").exists()
        with pytest.raises(FileExistsError):
            runner.prepare("exit", "other", options)

    def test_relative_root_nested_input(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = Runner(executable=_fake_exe(tmp_path, '#!/bin/sh\ncat "$2"\n'))
        options = ExecutionOptions(input_file="sub/model file.sup")
        result = runner.run("reset warnings", "case", options)
        assert result.stdout == "reset warnings"
        assert result.command == runner.command_line(result.input_file, options)
        assert result.folder == tmp_path / "suanpan-runs" / "case"

    def test_cleanup_on_launch_error(self, tmp_path):
        runner = Runner(executable=str(tmp_path / "missing"), work_root=tmp_path)
        with pytest.raises(FileNotFoundError):
            runner.run("exit", "case", cleanup=True)
        assert not (tmp_path / "case").exists()

    def test_prepare_failure_can_be_retried(self, tmp_path):
        runner = Runner(work_root=tmp_path)
        existing = tmp_path / "existing.sup"
        existing.write_text("original")
        with pytest.raises(FileExistsError):
            runner.prepare("exit", "case", ExecutionOptions(input_file=str(existing)))
        assert existing.read_text() == "original"
        options = ExecutionOptions(output_file="logs/results.txt")
        assert runner.prepare("exit", "case", options).is_file()
        assert (tmp_path / "case/logs").is_dir()

    def test_rejects_output_overwriting_input(self, tmp_path):
        runner = Runner(work_root=tmp_path)
        with pytest.raises(ValueError, match="different files"):
            runner.prepare("exit", "case", ExecutionOptions(output_file="./model.supan"))
        assert not (tmp_path / "case").exists()


@pytest.mark.skipif(not os.environ.get("SUANPAN_EXE"), reason="set SUANPAN_EXE for live tests")
def test_mass_commands_with_suanpan(tmp_path):
    from suanpan.domain import NodalMass, Node
    from suanpan.element import Mass, Mass2D, Mass3D

    model = Model(nodes=[Node(tag=1, coordinate=[0, 0, 0])])
    model.add(NodalMass(tag=1, node_tag=1, magnitude=10, dof="pinned"))
    for tag, cls in enumerate((Mass2D, Mass, Mass3D), start=2):
        model.add(cls(tag=tag, node=1, magnitude=10, dof_tags=[1, 2]))
    text = model.export_text() + "reset warnings errors\npeek element 1 2 3 4\nexit\n"
    result = Runner(work_root=tmp_path, timeout=15).run(
        text, "case 1", ExecutionOptions(input_file="inputs/model test.sup", no_color=True)
    )
    assert result.ok, result.stderr
    # suanPan can exit successfully after rejecting an input command.
    assert result.stdout.count("A point mass element.") == 4, result.stdout
