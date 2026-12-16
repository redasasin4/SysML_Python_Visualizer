import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sysml_v2_visualizer import kernel_api


SVG = ('<?xml version="1.0" encoding="UTF-8"?>'
       '<svg xmlns="http://www.w3.org/2000/svg">'
       '<text>\u00abpart def\u00bb \u2022</text></svg>')


class SvgEncodingTests(unittest.TestCase):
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
