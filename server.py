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


if __name__ == "__main__":
    mcp_server.run(transport="stdio")
