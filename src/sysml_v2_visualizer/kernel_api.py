#!/usr/bin/env python3
"""
SysML Kernel API - Direct Access to Official SysML v2 Visualization

This module provides programmatic access to the official SysML v2 Jupyter kernel,
enabling the generation of authentic SysML visualizations outside of Jupyter notebooks.

Key Features:
- Direct kernel communication using jupyter_client
- Automatic package detection from SysML code
- SVG output extraction and file saving
- Support for all %viz magic command options
- CI/CD ready implementation

Requirements:
- SysML v2 Jupyter kernel (conda install -c conda-forge jupyter-sysml-kernel)
- jupyter-client Python package

Example Usage:
    api = SysMLKernelAPI()
    if api.start_kernel():
        outputs = api.visualize(sysml_code)
        api.stop_kernel()

Author: Generated for SysML v2 visualization CI/CD pipeline
License: MIT
"""

import re
import sys
from tempfile import TemporaryFile

from jupyter_client import KernelManager

PRIMARY_STYLE_CHOICES = ("default", "stdcolor", "plantuml")
ADDITIONAL_STYLE_CHOICES = (
    "tb", "lr", "polyline", "ortholine", "showlib", "showinherited",
    "compmost", "comptree", "showimported", "hidemetadata", "showmetaclass",
    "eval", "nodemultiplicity", "edgemultiplicity", "implicitmultiplicity",
)


def stabilize_svg(svg):
    """Normalize kernel-generated identifiers and PlantUML checksums."""
    uuid = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
    svg = re.sub(
        rf'((?:href|xlink:href|title|xlink:title)="psysml:){uuid}(?=")',
        r"\g<1>00000000-0000-0000-0000-000000000000",
        svg,
    )
    svg = re.sub(
        rf"(\[\[psysml:){uuid}(?=\s|\]\])",
        r"\g<1>00000000-0000-0000-0000-000000000000",
        svg,
    )
    svg = re.sub(r"(?<=<!--MD5=\[)[0-9a-fA-F]{32}(?=\])", "0" * 32, svg)
    filters = re.findall(r'<filter\b[^>]*\bid="([^"]+)"', svg)
    for index, identifier in enumerate(filters):
        stable_id = f"stable-filter-{index}"
        svg = svg.replace(f'id="{identifier}"', f'id="{stable_id}"')
        svg = svg.replace(f"url(#{identifier})", f"url(#{stable_id})")
    return svg


class SysMLKernelAPI:
    """
    Python API for interfacing with the official SysML v2 Jupyter kernel.

    This class manages the lifecycle of a SysML v2 kernel and provides methods
    to execute SysML code and generate visualizations using the same engine
    that powers the Jupyter notebook %viz magic commands.

    Attributes:
        km: KernelManager instance for managing the SysML kernel
        kc: KernelClient instance for communicating with the kernel

    Example:
        >>> api = SysMLKernelAPI()
        >>> api.start_kernel()
        >>> outputs = api.visualize("package Demo { part def Vehicle; }")
        >>> api.stop_kernel()
    """

    def __init__(self, verbose=False):
        """Initialize the SysML Kernel API."""
        self.km = None
        self.kc = None
        self.verbose = verbose
        self._kernel_output = None

    def start_kernel(self):
        """
        Start the SysML v2 Jupyter kernel.

        Initializes a new SysML kernel instance and establishes communication
        channels. The kernel must be started before executing any SysML code.

        Returns:
            bool: True if kernel started successfully, False otherwise

        Raises:
            Exception: If kernel initialization fails
        """
        if self.verbose:
            print("Starting SysML kernel...")
        self.km = KernelManager(kernel_name='sysml')
        if self.verbose:
            self.km.start_kernel()
        else:
            self._kernel_output = TemporaryFile(mode="w+b")  # noqa: SIM115
            self.km.start_kernel(stdout=self._kernel_output, stderr=self._kernel_output)
        self.kc = self.km.client()
        self.kc.start_channels()

        # Wait for kernel to be ready
        try:
            self.kc.wait_for_ready(timeout=30)
            print("✅ SysML kernel is ready")
            return True
        except Exception as e:
            print(f"❌ Failed to start kernel: {e}")
            return False

    def execute_code(self, code):
        """Execute SysML code in the kernel"""
        if not self.kc:
            raise RuntimeError("Kernel not started")

        if self.verbose:
            print(f"Executing SysML code:\n{code}")

        # Execute the code
        msg_id = self.kc.execute(code)

        # Collect outputs
        outputs = []
        while True:
            try:
                msg = self.kc.get_iopub_msg(timeout=10)
                if msg['parent_header']['msg_id'] == msg_id:
                    if msg['msg_type'] == 'execute_result':
                        outputs.append({
                            'type': 'execute_result',
                            'data': msg['content']['data']
                        })
                    elif msg['msg_type'] == 'display_data':
                        outputs.append({
                            'type': 'display_data',
                            'data': msg['content']['data']
                        })
                    elif msg['msg_type'] == 'stream':
                        outputs.append({
                            'type': 'stream',
                            'name': msg['content']['name'],
                            'text': msg['content']['text']
                        })
                    elif msg['msg_type'] == 'error':
                        outputs.append({
                            'type': 'error',
                            'ename': msg['content']['ename'],
                            'evalue': msg['content']['evalue'],
                            'traceback': msg['content']['traceback']
                        })
                    elif msg['msg_type'] == 'status' and msg['content']['execution_state'] == 'idle':
                        break
            except Exception as e:
                print(f"Timeout or error getting message: {e}")
                break

        return outputs

    def visualize(self, sysml_code=None, view=None, style=None, element=None, adstyle=None):
        """
        Execute SysML code and generate visualization using %viz magic commands.

        This method combines SysML model execution with visualization generation
        using the official SysML kernel's %viz command with full feature support.

        Args:
            sysml_code (str, optional): SysML code to execute before visualization.
                                       If None, only %viz commands are executed.
            view (str, optional): Visualization view type. Options include:
                                 - 'Tree' (default): Hierarchical tree view
                                 - 'Interconnection': Connection/relationship view
                                 - 'Graph': Graph-based layout
                                 - 'Dependencies': Dependency relationships
            style (str, optional): Primary kernel style: 'default' (black and
                                   white), 'stdcolor', or 'plantuml'.
            adstyle (str or sequence of str, optional): Additional kernel
                style(s), such as 'lr' or 'ortholine'.
            element (str, optional): Specific element to visualize (e.g., 'Package::Element')

        Returns:
            list: List of kernel output messages, including display_data with SVG
                 content if visualization succeeds.

        Example:
            >>> outputs = api.visualize(sysml_code, view='Interconnection',
            ...                         style='stdcolor', adstyle='lr')
            >>> outputs = api.visualize(sysml_code, view='Tree', element='VehicleExample::Vehicle')
        """
        outputs = []

        # First execute the SysML code if provided
        if sysml_code:
            if self.verbose:
                print("Executing SysML model...")
            model_outputs = self.execute_code(sysml_code)
            outputs.extend(model_outputs)

        # Then execute %viz magic command
        if self.verbose:
            print("Generating visualization with %viz...")

        # Extract package name from previous outputs if needed
        package_name = None
        for output in outputs:
            if output['type'] == 'execute_result' and 'data' in output:
                text = output['data'].get('text/plain', '')
                if text.startswith('Package '):
                    # Extract package name like "Package Demo (id)"
                    import re
                    match = re.match(r'Package (\w+)', text)
                    if match:
                        package_name = match.group(1)
                        if self.verbose:
                            print(f"Detected package name: {package_name}")
                        break

        if not package_name:
            package_name = "Demo"  # fallback

        # Build %viz command with user-specified options
        viz_cmd = "%viz"

        # Add view option (default to Tree if not specified)
        view_type = view if view else "Tree"
        viz_cmd += f" --view {view_type}"

        # Add style option if specified
        if style:
            viz_cmd += f" --style {style}"
        additional_styles = [adstyle] if isinstance(adstyle, str) else list(adstyle or [])
        for additional_style in additional_styles:
            viz_cmd += f" --style {additional_style}"

        # Add target element (use user-specified element or detected package)
        target = element if element else package_name
        viz_cmd += f" {target}"

        if self.verbose:
            print(f"Executing: {viz_cmd}")
        viz_outputs = self.execute_code(viz_cmd)
        outputs.extend(viz_outputs)

        # Check if we got SVG output
        for output in viz_outputs:
            if output['type'] == 'display_data' and 'data' in output:
                if 'image/svg+xml' in output['data']:
                    print(f"✅ Got SVG with command: {viz_cmd}")
                    return outputs
            elif output['type'] == 'execute_result' and 'data' in output:
                if 'image/svg+xml' in output['data']:
                    print(f"✅ Got SVG with command: {viz_cmd}")
                    return outputs

        # If primary command failed, try fallback with Tree view
        if view_type != "Tree":
            print(f"Primary view '{view_type}' failed, trying Tree view as fallback...")
            fallback_cmd = "%viz --view Tree"
            if style:
                fallback_cmd += f" --style {style}"
            for additional_style in additional_styles:
                fallback_cmd += f" --style {additional_style}"
            fallback_cmd += f" {target}"
            if self.verbose:
                print(f"Executing fallback: {fallback_cmd}")
            fallback_outputs = self.execute_code(fallback_cmd)
            outputs.extend(fallback_outputs)

            for output in fallback_outputs:
                if output['type'] == 'display_data' and 'data' in output:
                    if 'image/svg+xml' in output['data']:
                        print(f"✅ Got SVG with fallback command: {fallback_cmd}")
                        return outputs
                elif output['type'] == 'execute_result' and 'data' in output:
                    if 'image/svg+xml' in output['data']:
                        print(f"✅ Got SVG with fallback command: {fallback_cmd}")
                        return outputs

        return outputs

    def visualize_file(self, output_file=None, view=None, style=None, element=None, adstyle=None):
        """
        Visualize all .sysml files and optionally save to output file.
        Auto-discovers all .sysml files in current directory and subdirectories.

        Args:
            output_file (str, optional): Path to save SVG output
            view (str, optional): Visualization view type
            style (str, optional): Primary kernel style
            adstyle (str or sequence of str, optional): Additional kernel styles
            element (str, optional): Specific element to visualize

        Returns:
            str: Path to output file or 'kernel_output.svg' if no output specified
        """

        from .utils import combine_sysml_files, find_sysml_files

        # Auto-discover all .sysml files
        sysml_files = find_sysml_files()
        if not sysml_files:
            raise FileNotFoundError("No .sysml files found in current directory or subdirectories")

        sysml_code = combine_sysml_files(sysml_files)
        return self.visualize_content(
            sysml_code, output_file, view=view, style=style, element=element,
            adstyle=adstyle
        )

    def visualize_content(self, sysml_content, output_file=None, view=None, style=None,
                          element=None, adstyle=None, stable=False):
        """
        Visualize SysML content and optionally save to output file.

        Args:
            sysml_content (str): SysML content to visualize
            output_file (str, optional): Path to save SVG output
            view (str, optional): Visualization view type
            style (str, optional): Primary kernel style
            adstyle (str or sequence of str, optional): Additional kernel styles
            element (str, optional): Specific element to visualize
            stable (bool): Normalize generated identifiers for repeatable output.

        Returns:
            str: Path to output file or 'kernel_output.svg' if no output specified
        """
        from pathlib import Path

        # Generate visualization
        try:
            if not self.start_kernel():
                raise RuntimeError("SysML kernel failed to start")
            outputs = self.visualize(
                sysml_content, view=view, style=style, element=element,
                adstyle=adstyle
            )

            # Extract SVG from outputs
            svg_content = None
            for output in outputs:
                if output['type'] == 'display_data' and 'data' in output:
                    if 'image/svg+xml' in output['data']:
                        svg_content = output['data']['image/svg+xml']
                        break
                elif output['type'] == 'execute_result' and 'data' in output:
                    if 'image/svg+xml' in output['data']:
                        svg_content = output['data']['image/svg+xml']
                        break

            if not svg_content:
                for output in outputs:
                    if output['type'] == 'error':
                        print(f"❌ {output['ename']}: {output['evalue']}", file=sys.stderr)
                    elif output['type'] == 'stream' and output['name'] == 'stderr':
                        print(output['text'], file=sys.stderr, end="")
                raise RuntimeError("No SVG content generated from kernel")

            if stable:
                svg_content = stabilize_svg(svg_content)

            # Save to output file
            output_path = output_file or "kernel_output.svg"
            Path(output_path).write_text(svg_content, encoding="utf-8")

            return output_path

        except Exception:
            if self._kernel_output:
                self._kernel_output.flush()
                self._kernel_output.seek(0)
                sys.stderr.write(self._kernel_output.read().decode("utf-8", errors="replace"))
            raise
        finally:
            self.stop_kernel()

    def stop_kernel(self):
        """Stop the kernel"""
        try:
            if self.kc:
                self.kc.stop_channels()
            if self.km and self.km.has_kernel:
                self.km.shutdown_kernel()
                print("✅ Kernel stopped")
        finally:
            if self._kernel_output:
                self._kernel_output.close()
                self._kernel_output = None

def main():
    import argparse

    parser = argparse.ArgumentParser(
        description='SysML v2 Kernel API - Direct access to official SysML visualization',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
    # Auto-discovery mode (finds all .sysml files)
    python kernel_api.py viz_file output.svg

    # Specify view type
    python kernel_api.py viz_file output.svg --view Interconnection
    python kernel_api.py viz_file output.svg --view Tree
    python kernel_api.py viz_file output.svg --view State
    python kernel_api.py viz_file output.svg --view Action

    # Add styling
    python kernel_api.py viz_file output.svg --view Tree --style stdcolor --adstyle lr

    # Visualize specific element
    python kernel_api.py viz_file output.svg --element PackageName::ElementName

    # Execute SysML code directly
    python kernel_api.py execute "package Demo { part def Vehicle; }" output.svg --view Interconnection

Available Views (from SysML kernel):
    Default        Default kernel view
    Tree           Hierarchical tree view (default)
    State          State-based view
    Interconnection Connection/relationship view
    Action         Action-based view
    Sequence       Sequence diagrams
    Case           Case-based view
    MIXED          Mixed view types

Available Primary Styles:
    default        Standard black-and-white style
    stdcolor       Standard color style
    plantuml       PlantUML style

Available Additional Styles:
    tb, lr, polyline, ortholine, showlib, showinherited, compmost,
    comptree, showimported, hidemetadata, showmetaclass, eval,
    nodemultiplicity, edgemultiplicity, implicitmultiplicity
        '''
    )

    parser.add_argument('command', 
                        choices=['execute', 'visualize', 'viz_file'],
                        help='Command to execute')

    parser.add_argument('input', 
                        nargs='?', 
                        help='SysML code (for execute/visualize commands)')

    parser.add_argument('output', 
                        nargs='?', 
                        default='kernel_output.svg',
                        help='Output SVG file (default: kernel_output.svg)')

    parser.add_argument('--view', 
                        choices=['Default', 'Tree', 'State', 'Interconnection', 'Action', 'Sequence', 'Case', 'MIXED'],
                        default='Tree', 
                        help='Visualization view type (default: Tree)')

    parser.add_argument('--style',
                        help="Primary kernel style",
                        type=str.lower,
                        choices=PRIMARY_STYLE_CHOICES
    )

    parser.add_argument('--adstyle',
                        help="Additional kernel style (repeatable)",
                        type=str.lower,
                        choices=ADDITIONAL_STYLE_CHOICES,
                        action='append'
    )

    parser.add_argument('--element', 
                        help='Specific element to visualize (e.g., Package::Element)')

    args = parser.parse_args()

    command = args.command
    output_file = args.output

    api = SysMLKernelAPI()

    try:
        if not api.start_kernel():
            sys.exit(1)

        if command == "execute":
            if not args.input:
                print("Error: Input SysML code is required for execute command")
                sys.exit(1)
            code = args.input
            outputs = api.execute_code(code)

        elif command == "visualize":
            if not args.input:
                print("Error: Input SysML code is required for visualize command")
                sys.exit(1)
            code = args.input
            outputs = api.visualize(
                code, view=args.view, style=args.style, element=args.element,
                adstyle=args.adstyle
            )

        elif command == "viz_file":
            # Auto-discover all .sysml files instead of requiring specific input file
            outputs = api.visualize_file(
                view=args.view, style=args.style, element=args.element,
                adstyle=args.adstyle
            )

        else:
            print(f"Unknown command: {command}")
            sys.exit(1)

        # Process outputs
        print("\n" + "="*50)
        print("KERNEL OUTPUTS:")
        print("="*50)

        svg_content = None
        for i, output in enumerate(outputs):
            print(f"\n--- Output {i+1} ---")
            print(f"Type: {output['type']}")

            if output['type'] == 'display_data' and 'data' in output:
                data = output['data']
                print(f"Display data keys: {list(data.keys())}")

                if 'image/svg+xml' in data:
                    svg_content = data['image/svg+xml']
                    print("📊 SVG visualization found!")
                    print(f"SVG length: {len(svg_content)} characters")

                    # Save SVG to file
                    with open(output_file, 'w', encoding='utf-8') as f:
                        f.write(svg_content)
                    print(f"💾 Saved visualization to: {output_file}")

                if 'text/plain' in data:
                    print(f"Text: {data['text/plain']}")

                if 'text/html' in data:
                    print("HTML content found")
                    print(f"HTML length: {len(data['text/html'])} characters")

            elif output['type'] == 'execute_result' and 'data' in output:
                data = output['data']
                print(f"Execute result keys: {list(data.keys())}")

                if 'image/svg+xml' in data:
                    svg_content = data['image/svg+xml']
                    print("📊 SVG visualization found in execute_result!")
                    print(f"SVG length: {len(svg_content)} characters")

                    # Save SVG to file
                    with open(output_file, 'w', encoding='utf-8') as f:
                        f.write(svg_content)
                    print(f"💾 Saved visualization to: {output_file}")

                if 'text/plain' in data:
                    plain_text = data['text/plain']
                    print(f"Plain text: {plain_text}")

                    # Check if it contains SVG content as text
                    if '<svg' in plain_text.lower():
                        print("📊 SVG content found in text/plain!")
                        svg_content = plain_text
                        with open(output_file, 'w', encoding='utf-8') as f:
                            f.write(svg_content)
                        print(f"💾 Saved SVG from text to: {output_file}")

            elif output['type'] == 'stream':
                print(f"{output['name']}: {output['text']}")

            elif output['type'] == 'error':
                print(f"❌ Error: {output['ename']}: {output['evalue']}")
                if 'traceback' in output:
                    print("Traceback:")
                    for line in output['traceback']:
                        print(f"  {line}")

        if svg_content:
            print("\n✅ Visualization generated successfully!")
        else:
            print("\n⚠️  No SVG visualization found in outputs")

    except KeyboardInterrupt:
        print("\\n🛑 Interrupted by user")
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        api.stop_kernel()

if __name__ == "__main__":
    main()