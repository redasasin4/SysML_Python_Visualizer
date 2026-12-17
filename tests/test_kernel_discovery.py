import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sysml_v2_visualizer import utils


class KernelDiscoveryTests(unittest.TestCase):
    def test_discovers_conda_kernel_from_windows_library_bin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conda = root / "miniforge3"
            kernels = conda / "share" / "jupyter" / "kernels" / "sysml"
            kernels.mkdir(parents=True)
            conda_bin = conda / "Library" / "bin"
            conda_bin.mkdir(parents=True)

            with patch.object(Path, "home", return_value=root / "home"), \
                    patch.object(utils, "find_conda_path", return_value=str(conda_bin)):
                self.assertIn(str(conda / "share" / "jupyter"),
                              utils.find_system_kernel_paths())

    def test_setup_preserves_existing_paths_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            discovered = str(root / "jupyter")
            existing = str(root / "jupyter-other")
            with patch.dict(os.environ, {"JUPYTER_PATH": existing}), \
                    patch.object(utils, "find_system_kernel_paths", return_value=[discovered]):
                utils.setup_jupyter_environment()
                utils.setup_jupyter_environment()
                self.assertEqual(os.environ["JUPYTER_PATH"].split(os.pathsep),
                                 [discovered, existing])


if __name__ == "__main__":
    unittest.main()
