import argparse
import sys

from mcp.server.fastmcp import FastMCP

from config import load_config, get_vm
from vmrun import vmrun_exec, build_guest_args, VmrunError

# Parse config path from command line
parser = argparse.ArgumentParser()
parser.add_argument('--config', required=True, help='Path to config.json')
args, _ = parser.parse_known_args()

config = load_config(args.config)
VMRUN = config['vmrun_path']
DEFAULT_TIMEOUT = config['default_timeout']

mcp_server = FastMCP("vmware")


# --- VM Lifecycle ---

@mcp_server.tool()
def vm_list() -> str:
    """List all configured VM profiles and their running status."""
    try:
        output = vmrun_exec(VMRUN, ['list'], timeout=DEFAULT_TIMEOUT)
    except VmrunError as e:
        return f"Error listing running VMs: {e}"

    running_vmx = [line.strip().lower() for line in output.strip().splitlines()[1:]]
    lines = []
    for name, vm in config['vms'].items():
        vmx = vm['vmx']
        status = "RUNNING" if vmx.lower() in running_vmx else "STOPPED"
        desc = vm.get('description', '')
        lines.append(f"  {name}: {status} — {vmx}" + (f" ({desc})" if desc else ""))
    return "Configured VMs:\n" + "\n".join(lines)


@mcp_server.tool()
def vm_start(vm: str, nogui: bool = True) -> str:
    """Start a VM.

    Args:
        vm: VM profile name from config
        nogui: Start without GUI window (default true)
    """
    vm_config = get_vm(config, vm)
    gui_arg = 'nogui' if nogui else 'gui'
    try:
        vmrun_exec(VMRUN, ['start', vm_config['vmx'], gui_arg], timeout=DEFAULT_TIMEOUT)
        return f"VM '{vm}' started successfully ({gui_arg})"
    except VmrunError as e:
        return f"Error starting VM '{vm}': {e}"


@mcp_server.tool()
def vm_stop(vm: str, hard: bool = False) -> str:
    """Stop a VM.

    Args:
        vm: VM profile name from config
        hard: If true, power off immediately; if false, graceful shutdown
    """
    vm_config = get_vm(config, vm)
    mode = 'hard' if hard else 'soft'
    try:
        vmrun_exec(VMRUN, ['stop', vm_config['vmx'], mode], timeout=DEFAULT_TIMEOUT)
        return f"VM '{vm}' stopped ({mode})"
    except VmrunError as e:
        return f"Error stopping VM '{vm}': {e}"


@mcp_server.tool()
def vm_restart(vm: str, hard: bool = False) -> str:
    """Reset/restart a VM.

    Args:
        vm: VM profile name from config
        hard: If true, hard reset; if false, graceful restart
    """
    vm_config = get_vm(config, vm)
    mode = 'hard' if hard else 'soft'
    try:
        vmrun_exec(VMRUN, ['reset', vm_config['vmx'], mode], timeout=DEFAULT_TIMEOUT)
        return f"VM '{vm}' restarted ({mode})"
    except VmrunError as e:
        return f"Error restarting VM '{vm}': {e}"


# --- Snapshots ---

@mcp_server.tool()
def vm_snapshot_list(vm: str) -> str:
    """List all snapshots for a VM.

    Args:
        vm: VM profile name from config
    """
    vm_config = get_vm(config, vm)
    try:
        output = vmrun_exec(VMRUN, ['listSnapshots', vm_config['vmx']], timeout=DEFAULT_TIMEOUT)
        return output.strip()
    except VmrunError as e:
        return f"Error listing snapshots for '{vm}': {e}"


@mcp_server.tool()
def vm_snapshot_create(vm: str, name: str) -> str:
    """Create a named snapshot of a VM.

    Args:
        vm: VM profile name from config
        name: Name for the new snapshot
    """
    vm_config = get_vm(config, vm)
    try:
        vmrun_exec(VMRUN, ['snapshot', vm_config['vmx'], name], timeout=300)
        return f"Snapshot '{name}' created for VM '{vm}'"
    except VmrunError as e:
        return f"Error creating snapshot: {e}"


@mcp_server.tool()
def vm_snapshot_restore(vm: str, name: str) -> str:
    """Revert a VM to a named snapshot.

    Args:
        vm: VM profile name from config
        name: Snapshot name to restore
    """
    vm_config = get_vm(config, vm)
    try:
        vmrun_exec(VMRUN, ['revertToSnapshot', vm_config['vmx'], name], timeout=300)
        return f"VM '{vm}' reverted to snapshot '{name}'"
    except VmrunError as e:
        return f"Error restoring snapshot: {e}"


@mcp_server.tool()
def vm_snapshot_delete(vm: str, name: str) -> str:
    """Delete a snapshot from a VM.

    Args:
        vm: VM profile name from config
        name: Snapshot name to delete
    """
    vm_config = get_vm(config, vm)
    try:
        vmrun_exec(VMRUN, ['deleteSnapshot', vm_config['vmx'], name], timeout=300)
        return f"Snapshot '{name}' deleted from VM '{vm}'"
    except VmrunError as e:
        return f"Error deleting snapshot: {e}"


# --- File Operations ---

@mcp_server.tool()
def vm_copy_to_guest(vm: str, host_path: str, guest_path: str) -> str:
    """Copy a file from the host to the guest VM.

    Args:
        vm: VM profile name from config
        host_path: Source file path on host (Windows format)
        guest_path: Destination file path in guest
    """
    vm_config = get_vm(config, vm)
    guest_args = build_guest_args(vm_config,
        ['copyFileFromHostToGuest', vm_config['vmx'], host_path, guest_path])
    try:
        vmrun_exec(VMRUN, guest_args, timeout=DEFAULT_TIMEOUT)
        return f"Copied {host_path} -> guest:{guest_path}"
    except VmrunError as e:
        return f"Error copying to guest: {e}"


@mcp_server.tool()
def vm_copy_from_guest(vm: str, guest_path: str, host_path: str) -> str:
    """Copy a file from the guest VM to the host.

    Args:
        vm: VM profile name from config
        guest_path: Source file path in guest
        host_path: Destination file path on host (Windows format)
    """
    vm_config = get_vm(config, vm)
    guest_args = build_guest_args(vm_config,
        ['copyFileFromGuestToHost', vm_config['vmx'], guest_path, host_path])
    try:
        vmrun_exec(VMRUN, guest_args, timeout=DEFAULT_TIMEOUT)
        return f"Copied guest:{guest_path} -> {host_path}"
    except VmrunError as e:
        return f"Error copying from guest: {e}"


@mcp_server.tool()
def vm_file_exists(vm: str, guest_path: str) -> str:
    """Check if a file exists in the guest VM.

    Args:
        vm: VM profile name from config
        guest_path: File path to check in guest
    """
    vm_config = get_vm(config, vm)
    guest_args = build_guest_args(vm_config,
        ['fileExistsInGuest', vm_config['vmx'], guest_path])
    try:
        vmrun_exec(VMRUN, guest_args, timeout=DEFAULT_TIMEOUT)
        return f"File exists: {guest_path}"
    except VmrunError as e:
        if "does not exist" in str(e).lower():
            return f"File does not exist: {guest_path}"
        return f"Error checking file: {e}"


@mcp_server.tool()
def vm_directory_exists(vm: str, guest_path: str) -> str:
    """Check if a directory exists in the guest VM.

    Args:
        vm: VM profile name from config
        guest_path: Directory path to check in guest
    """
    vm_config = get_vm(config, vm)
    guest_args = build_guest_args(vm_config,
        ['directoryExistsInGuest', vm_config['vmx'], guest_path])
    try:
        vmrun_exec(VMRUN, guest_args, timeout=DEFAULT_TIMEOUT)
        return f"Directory exists: {guest_path}"
    except VmrunError as e:
        if "does not exist" in str(e).lower():
            return f"Directory does not exist: {guest_path}"
        return f"Error checking directory: {e}"


if __name__ == "__main__":
    mcp_server.run(transport="stdio")
