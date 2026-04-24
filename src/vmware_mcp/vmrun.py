import os
import platform
import re
import subprocess
import sys


class VmrunError(Exception):
    """Raised when vmrun returns a non-zero exit code."""
    pass


def _running_in_wsl():
    """Return True when this Python interpreter is running inside WSL.

    The MCP server historically assumed WSL (converting Windows paths
    to /mnt/c/... before passing to subprocess). That breaks when the
    server runs natively on Windows, where the /mnt/ mount point does
    not exist. Detection:
      - sys.platform == 'linux' AND 'microsoft' in uname().release
    Native Windows (sys.platform == 'win32') returns False.
    """
    if sys.platform != 'linux':
        return False
    try:
        return 'microsoft' in platform.uname().release.lower()
    except Exception:
        return False


def win_to_wsl_path(win_path):
    """Convert a Windows path (C:\\foo\\bar) to WSL mount path (/mnt/c/foo/bar).

    Only converts the executable path so subprocess can find it.
    VMX paths passed as arguments stay in Windows format since vmrun.exe expects them.

    NOTE: only meaningful when this process runs inside WSL. On
    native Windows we pass the path through unchanged so
    subprocess.run can find vmrun.exe via its Windows path.
    """
    if not _running_in_wsl():
        return win_path
    m = re.match(r'^([A-Za-z]):[\\\/]', win_path)
    if m:
        drive = m.group(1).lower()
        rest = win_path[3:].replace('\\', '/')
        return f"/mnt/{drive}/{rest}"
    return win_path


def vmrun_exec(vmrun_path, args, timeout=120):
    """
    Execute a vmrun command and return stdout.

    Args:
        vmrun_path: path to vmrun.exe. In WSL, a Windows-style path
            is auto-converted to /mnt/c/... ; on native Windows it
            is used as-is.
        args: list of arguments (e.g. ['list'])
        timeout: subprocess timeout in seconds

    Returns:
        stdout string on success

    Raises:
        VmrunError on non-zero exit code, timeout, or missing binary
    """
    exe_path = win_to_wsl_path(vmrun_path)
    cmd = [exe_path, '-T', 'ws'] + args
    print(f"vmrun: {' '.join(cmd)}", file=sys.stderr)

    # On native Windows, subprocess.run resolves bare exe paths via
    # PATH but not via the shell, which fails on paths with spaces
    # unless we pre-validate. Report a clear error if the binary
    # isn't reachable — historically the FileNotFoundError path
    # showed the original path even after path conversion, which
    # misled users.
    if not os.path.isfile(exe_path):
        raise VmrunError(
            f"vmrun not found at: {exe_path} "
            f"(original config value: {vmrun_path}; "
            f"wsl-mode={_running_in_wsl()})"
        )

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise VmrunError(f"vmrun timed out after {timeout}s: {' '.join(args)}")
    except FileNotFoundError:
        # Shouldn't happen after the isfile check above, but kept
        # as defense in depth.
        raise VmrunError(
            f"vmrun not found at: {exe_path} "
            f"(original config value: {vmrun_path})"
        )

    if result.returncode != 0:
        stderr = result.stderr.strip()
        stdout = result.stdout.strip()
        msg = stderr or stdout or f"exit code {result.returncode}"
        raise VmrunError(f"vmrun failed: {msg}")

    return result.stdout


def build_guest_args(vm_config, base_args):
    """
    Prepend -gu/-gp guest credentials to args if configured.

    Args:
        vm_config: VM dict from config (with guest_user, guest_password)
        base_args: the vmrun command args

    Returns:
        full args list with credentials prepended
    """
    auth_args = []
    if 'guest_user' in vm_config and 'guest_password' in vm_config:
        auth_args = ['-gu', vm_config['guest_user'], '-gp', vm_config['guest_password']]
    return auth_args + base_args
