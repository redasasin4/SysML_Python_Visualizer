import contextlib
import io
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sysml_v2_visualizer import cli, kernel_api


class FakeKernelClient:
    def __init__(self, with_svg=True):
        self.with_svg = with_svg
        self.messages = []

    def start_channels(self):
        pass

    def stop_channels(self):
        pass

    def wait_for_ready(self, timeout):
        pass

    def execute(self, code):
        self.messages = []
        if code.startswith("%viz") and self.with_svg:
            self.messages.append({
                "parent_header": {"msg_id": "1"},
                "msg_type": "display_data",
                "content": {"data": {"image/svg+xml": "<svg/>"}},
            })
        elif code.startswith("%viz"):
            self.messages.append({
                "parent_header": {"msg_id": "1"},
                "msg_type": "error",
                "content": {
                    "ename": "ModelError",
                    "evalue": "invalid model",
                    "traceback": [],
                },
            })
        self.messages.append({
            "parent_header": {"msg_id": "1"},
            "msg_type": "status",
            "content": {"execution_state": "idle"},
        })
        return "1"

    def get_iopub_msg(self, timeout):
        return self.messages.pop(0)


class KernelOutputTests(unittest.TestCase):
    def run_visualizer(self, verbose=False, with_svg=True):
        class FakeKernelManager:
            has_kernel = True

            def __init__(self, kernel_name):
                self.client_instance = FakeKernelClient(with_svg)

            def start_kernel(self, **kwargs):
                for stream in ("stdout", "stderr"):
                    if stream in kwargs:
                        os.write(kwargs[stream].fileno(), b"kernel diagnostic\n")
                    else:
                        print("kernel diagnostic")

            def client(self):
                return self.client_instance

            def shutdown_kernel(self):
                pass

        with TemporaryDirectory() as directory:
            model = Path(directory) / "model.sysml"
            model.write_text("package Demo {}", encoding="utf-8")
            output = Path(directory) / "diagram.svg"
            captured = io.StringIO()
            argv = ["sysml-visualize", str(output)]
            if verbose:
                argv.append("--verbose")
            with patch.object(kernel_api, "KernelManager", FakeKernelManager), \
                    patch.object(cli, "find_sysml_files", return_value=[str(model)]), \
                    patch.object(cli, "validate_method_dependencies", return_value=[]), \
                    patch.object(sys, "argv", argv), \
                    contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
                with self.assertRaises(SystemExit) as result:
                    cli.main()
            return result.exception.code == 0, captured.getvalue()

    def test_default_hides_details_but_keeps_success(self):
        success, output = self.run_visualizer()
        self.assertTrue(success)
        self.assertIn("✅", output)
        self.assertNotIn("package Demo {}", output)
        self.assertNotIn("kernel diagnostic", output)

    def test_verbose_shows_model_and_kernel_output(self):
        success, output = self.run_visualizer(verbose=True)
        self.assertTrue(success)
        self.assertIn("package Demo {}", output)
        self.assertIn("kernel diagnostic", output)

    def test_failure_shows_captured_kernel_output(self):
        success, output = self.run_visualizer(with_svg=False)
        self.assertFalse(success)
        self.assertIn("kernel diagnostic", output)
        self.assertIn("invalid model", output)
        self.assertIn("No SVG content generated", output)

    def test_startup_error_is_not_masked_by_shutdown(self):
        class FailingKernelManager:
            has_kernel = False

            def __init__(self, kernel_name):
                pass

            def start_kernel(self, **kwargs):
                os.write(kwargs["stderr"].fileno(), b"startup diagnostic\n")
                raise RuntimeError("startup failed")

            def shutdown_kernel(self):
                raise AssertionError("kernel was never started")

        output = io.StringIO()
        with patch.object(kernel_api, "KernelManager", FailingKernelManager), \
                contextlib.redirect_stderr(output):
            with self.assertRaisesRegex(RuntimeError, "startup failed"):
                kernel_api.SysMLKernelAPI().visualize_content("package Demo {}")
        self.assertIn("startup diagnostic", output.getvalue())
