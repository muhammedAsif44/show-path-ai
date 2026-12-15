from pathlib import Path

import pytest

from showpath_agent.evals import cli


def test_arguments() -> None:
    args = cli.parse_args(["run", "--product", "orvynpms"])
    assert (args.command, args.product, args.no_report) == ("run", "orvynpms", False)
    assert args.only == "pages,questions,workflows"
    with pytest.raises(SystemExit):
        cli.parse_args(["run"])  # --product is required


async def test_an_unknown_part_is_refused_before_anything_runs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = cli.parse_args(["run", "--product", "x", "--only", "pages,nonsense"])
    assert await cli.run(args) == 2
    assert "nonsense" in capsys.readouterr().out


async def test_a_typo_in_a_data_file_stops_with_exit_code_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "questions.yaml").write_text(
        "- {id: a, question: 'Hello there?'}", encoding="utf-8"
    )
    args = cli.parse_args(["run", "--product", "x", "--evals-dir", str(tmp_path)])
    assert await cli.run(args) == 2
    assert "questions.yaml" in capsys.readouterr().out
