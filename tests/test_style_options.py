import contextlib
import io
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sysml_v2_visualizer import cli, kernel_api


class StyleOptionTests(unittest.TestCase):
    def test_cli_style_choices_and_combinations_succeed(self):
        cases = [
            (["--style", style], {"style": style})
            for style in cli.PRIMARY_STYLE_CHOICES
        ]
        cases.extend(
            (["--adstyle", style], {"adstyle": [style]})
            for style in cli.ADDITIONAL_STYLE_CHOICES
        )
        cases.append((
            [
                "--style", "STDCOLOR",
                "--adstyle", "LR",
                "--adstyle", "ORTHOLINE",
            ],
            {"style": "stdcolor", "adstyle": ["lr", "ortholine"]},
        ))
        cases.extend(
            (
                ["--style", primary.upper(), "--adstyle", additional.upper()],
                {"style": primary, "adstyle": [additional]},
            )
            for primary in cli.PRIMARY_STYLE_CHOICES
            for additional in cli.ADDITIONAL_STYLE_CHOICES
        )

        for style_args, expected_styles in cases:
            with self.subTest(style_args=style_args), TemporaryDirectory() as directory:
                root = Path(directory)
                model = root / "model.sysml"
                model.write_text("package Demo {}", encoding="utf-8")
                output = root / "diagram.svg"

                class SuccessfulVisualizer:
                    received_styles = None

                    def visualize_content(self, content, output_file, **kwargs):
                        self.received_styles = kwargs
                        Path(output_file).write_text("<svg/>", encoding="utf-8")
                        return output_file

                visualizer = SuccessfulVisualizer()
                with patch.object(cli, "SysMLKernelAPI", return_value=visualizer), \
                        patch.object(cli, "find_sysml_files", return_value=[model]), \
                        patch.object(cli, "combine_sysml_files", return_value="package Demo {}"), \
                        patch.object(cli, "validate_method_dependencies", return_value=[]), \
                        patch.object(
                            sys,
                            "argv",
                            ["sysml-visualize", str(output), *style_args],
                        ), \
                        contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as result:
                        cli.main()

                self.assertEqual(result.exception.code, 0)
                self.assertEqual(visualizer.received_styles, expected_styles)
                self.assertEqual(output.read_text(encoding="utf-8"), "<svg/>")

    def test_invalid_style_is_not_hidden_by_tree_fallback(self):
        api = kernel_api.SysMLKernelAPI()
        commands = []

        def execute_code(command):
            commands.append(command)
            if command.startswith("%viz") and "--style sysmlbw" in command:
                return [{
                    "type": "error",
                    "ename": "IllegalArgumentException",
                    "evalue": "Invalid Style: sysmlbw",
                    "traceback": [],
                }]
            if command.startswith("%viz"):
                return [{
                    "type": "display_data",
                    "data": {"image/svg+xml": "<svg/>"},
                }]
            return []

        stderr = io.StringIO()
        stdout = io.StringIO()
        with TemporaryDirectory() as directory:
            with patch.object(api, "start_kernel"), \
                    patch.object(api, "execute_code", side_effect=execute_code), \
                    patch.object(api, "stop_kernel"), \
                    contextlib.redirect_stderr(stderr), \
                    contextlib.redirect_stdout(stdout):
                with self.assertRaisesRegex(RuntimeError, "No SVG content generated"):
                    api.visualize_content(
                        "package Demo {}",
                        str(Path(directory) / "diagram.svg"),
                        view="Interconnection",
                        style="sysmlbw",
                        adstyle="lr",
                        element="Demo",
                    )

        viz_commands = [command for command in commands if command.startswith("%viz")]
        self.assertEqual(len(viz_commands), 2)
        self.assertTrue(all("--style sysmlbw" in command
                            for command in viz_commands))
        self.assertTrue(all("--style lr" in command
                            for command in viz_commands))
        self.assertIn("Invalid Style: sysmlbw", stderr.getvalue())

    def test_visualize_stacks_additional_styles(self):
        api = kernel_api.SysMLKernelAPI()
        commands = []

        def execute_code(command):
            commands.append(command)
            if command.startswith("%viz --view Interconnection"):
                return [{"type": "error", "ename": "Error", "evalue": "No view", "traceback": []}]
            if command.startswith("%viz"):
                return [{
                    "type": "display_data",
                    "data": {"image/svg+xml": "<svg/>"},
                }]
            return []

        with patch.object(api, "execute_code", side_effect=execute_code), \
                contextlib.redirect_stdout(io.StringIO()):
            api.visualize(
                "package Demo {}",
                view="Interconnection",
                style="stdcolor",
                adstyle=["lr", "ortholine"],
                element="Demo",
            )

        self.assertEqual(
            [command for command in commands if command.startswith("%viz")],
            [
                "%viz --view Interconnection --style stdcolor --style lr --style ortholine Demo",
                "%viz --view Tree --style stdcolor --style lr --style ortholine Demo",
            ],
        )


if __name__ == "__main__":
    unittest.main()
