import re
import subprocess
import sys


class VmrunError(Exception):
    """Raised when vmrun returns a non-zero exit code."""
    pass


def win_to_wsl_path(win_path):
    """Convert a Windows path (C:\\foo\\bar) to WSL mount path (/mnt/c/foo/bar).

    Only converts the executable path so subprocess can find it.
    VMX paths passed as arguments stay in Windows format since vmrun.exe expects them.
    """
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
        vmrun_path: Windows path to vmrun.exe (auto-converted to WSL path)
        args: list of arguments (e.g. ['-T', 'ws', 'list'])
        timeout: subprocess timeout in seconds

    Returns:
        stdout string on success

    Raises:
        VmrunError on non-zero exit code or timeout
    """
    exe_path = win_to_wsl_path(vmrun_path)
    cmd = [exe_path, '-T', 'ws'] + args
    print(f"vmrun: {' '.join(cmd)}", file=sys.stderr)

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
        raise VmrunError(f"vmrun not found at: {vmrun_path}")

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
