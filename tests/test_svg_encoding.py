import contextlib
import io
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from sysml_v2_visualizer import cli, kernel_api


SVG = ('<?xml version="1.0" encoding="UTF-8"?>'
       '<svg xmlns="http://www.w3.org/2000/svg">'
       '<text>\u00abpart def\u00bb \u2022</text></svg>')


class SvgEncodingTests(unittest.TestCase):
    def test_stable_cli_normalizes_generated_ids_but_preserves_diagram_changes(self):
        def svg(identifier, filter_id, checksum, label):
            return (
                '<svg xmlns="http://www.w3.org/2000/svg" '
                'xmlns:xlink="http://www.w3.org/1999/xlink">'
                f'<defs><filter id="{filter_id}"/></defs>'
                f'<!--MD5=[{checksum}] entity-->'
                f'<a href="psysml:{identifier}" xlink:href="psysml:{identifier}" '
                f'title="psysml:{identifier}"><text filter="url(#{filter_id})">'
                f'{label}</text></a><!--@startuml\n'
                f'part "{label}" [[psysml:{identifier} ]]\n@enduml--></svg>'
            )

        one = svg("12345678-1234-4234-8234-123456789abc", "fabc", "a" * 32, "Robot")
        two = svg("abcdefab-abcd-4abc-8abc-abcdefabcdef", "fxyz", "b" * 32, "Robot")
        changed = svg("abcdefab-abcd-4abc-8abc-abcdefabcdef", "fxyz", "b" * 32, "Human")

        def run(raw, stable):
            api = kernel_api.SysMLKernelAPI()
            outputs = [{"type": "display_data", "data": {"image/svg+xml": raw}}]
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                output = root / "diagram.svg"
                with patch.object(cli, "SysMLKernelAPI", return_value=api), \
                        patch.object(cli, "find_sysml_files", return_value=["model.sysml"]), \
                        patch.object(cli, "combine_sysml_files", return_value="package Demo {}"), \
                        patch.object(cli, "validate_method_dependencies", return_value=[]), \
                        patch.object(api, "start_kernel"), \
                        patch.object(api, "visualize", return_value=outputs), \
                        patch.object(api, "stop_kernel"), \
                        patch.object(sys, "argv", ["sysml-visualize", str(output)] +
                                     (["--stable"] if stable else [])), \
                        contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as result:
                        cli.main()
                self.assertEqual(result.exception.code, 0)
                return output.read_text(encoding="utf-8")

        self.assertEqual(run(one, False), one)
        stable_output = run(one, True)
        self.assertEqual(stable_output, run(two, True))
        self.assertNotEqual(stable_output, run(changed, True))
        root = ET.fromstring(stable_output)
        ns = {"svg": "http://www.w3.org/2000/svg"}
        filter_id = root.find(".//svg:filter", ns).get("id")
        self.assertEqual(root.find(".//svg:text", ns).get("filter"), f"url(#{filter_id})")

    def test_stable_output_preserves_visible_psysml_text(self):
        svg = ('<svg><text>psysml:12345678-1234-4234-8234-123456789abc'
               '</text></svg>')
        self.assertEqual(kernel_api.stabilize_svg(svg), svg)

    def test_visualize_content_writes_utf8(self):
        api = kernel_api.SysMLKernelAPI()
        outputs = [{"type": "display_data", "data": {"image/svg+xml": SVG}}]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "diagram.svg"
            with patch.object(api, "start_kernel"), \
                    patch.object(api, "visualize", return_value=outputs), \
                    patch.object(api, "stop_kernel"):
                api.visualize_content("package Demo {}", str(output))
            self.assertEqual(output.read_bytes(), SVG.encode("utf-8"))

    def test_command_writes_utf8_for_each_svg_output(self):
        messages = [
            {"type": "display_data", "data": {"image/svg+xml": SVG}},
            {"type": "execute_result", "data": {"image/svg+xml": SVG}},
            {"type": "execute_result", "data": {"text/plain": SVG}},
        ]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "diagram.svg"
            for message in messages:
                with self.subTest(message=message):
                    with patch.object(sys, "argv", ["kernel_api", "execute", "model", str(output)]), \
                            patch.object(kernel_api.SysMLKernelAPI, "start_kernel", return_value=True), \
                            patch.object(kernel_api.SysMLKernelAPI, "execute_code", return_value=[message]), \
                            patch.object(kernel_api.SysMLKernelAPI, "stop_kernel"), \
                            contextlib.redirect_stdout(io.StringIO()):
                        kernel_api.main()
                    self.assertEqual(output.read_bytes(), SVG.encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
