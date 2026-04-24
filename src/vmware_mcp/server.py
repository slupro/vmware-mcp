import argparse
import sys

from mcp.server.fastmcp import FastMCP

from vmware_mcp.config import load_config, get_vm
from vmware_mcp.vmrun import vmrun_exec, build_guest_args, VmrunError


def main():
    parser = argparse.ArgumentParser(description="VMware Workstation MCP Server")
    parser.add_argument('--config', required=True, help='Path to config.json')
    args, _ = parser.parse_known_args()

    config = load_config(args.config)
    vmrun_path = config['vmrun_path']
    default_timeout = config['default_timeout']

    mcp_server = FastMCP("vmware")

    # --- VM Lifecycle ---

    @mcp_server.tool()
    def vm_list() -> str:
        """List all configured VM profiles and their running status."""
        try:
            output = vmrun_exec(vmrun_path, ['list'], timeout=default_timeout)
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
            vmrun_exec(vmrun_path, ['start', vm_config['vmx'], gui_arg], timeout=default_timeout)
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
            vmrun_exec(vmrun_path, ['stop', vm_config['vmx'], mode], timeout=default_timeout)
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
            vmrun_exec(vmrun_path, ['reset', vm_config['vmx'], mode], timeout=default_timeout)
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
            output = vmrun_exec(vmrun_path, ['listSnapshots', vm_config['vmx']], timeout=default_timeout)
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
            vmrun_exec(vmrun_path, ['snapshot', vm_config['vmx'], name], timeout=300)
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
            vmrun_exec(vmrun_path, ['revertToSnapshot', vm_config['vmx'], name], timeout=300)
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
            vmrun_exec(vmrun_path, ['deleteSnapshot', vm_config['vmx'], name], timeout=300)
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
            vmrun_exec(vmrun_path, guest_args, timeout=default_timeout)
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
            vmrun_exec(vmrun_path, guest_args, timeout=default_timeout)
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
            vmrun_exec(vmrun_path, guest_args, timeout=default_timeout)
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
            vmrun_exec(vmrun_path, guest_args, timeout=default_timeout)
            return f"Directory exists: {guest_path}"
        except VmrunError as e:
            if "does not exist" in str(e).lower():
                return f"Directory does not exist: {guest_path}"
            return f"Error checking directory: {e}"

    # --- Guest Execution & Verification ---

    @mcp_server.tool()
    def vm_run_command(vm: str, command: str, args: str = "", no_wait: bool = False, interactive: bool = False, timeout: int = 0) -> str:
        """Run a program in the guest VM.

        Args:
            vm: VM profile name from config
            command: Full path to the program in guest (e.g. C:\\test\\Agent.exe)
            args: Command line arguments (optional)
            no_wait: If true, return immediately without waiting for program to finish
            interactive: If true, run in interactive desktop session (requires guest_user to match logged-in user)
            timeout: Timeout in seconds (0 = use default)
        """
        vm_config = get_vm(config, vm)
        run_timeout = timeout if timeout > 0 else default_timeout

        cmd_args = ['runProgramInGuest', vm_config['vmx']]
        if no_wait:
            cmd_args.append('-noWait')
        if interactive:
            cmd_args.append('-interactive')
        cmd_args.append(command)
        if args:
            cmd_args.append(args)

        guest_args = build_guest_args(vm_config, cmd_args)
        try:
            output = vmrun_exec(vmrun_path, guest_args, timeout=run_timeout)
            result = output.strip()
            if no_wait:
                return f"Program started (no-wait): {command}"
            return f"Program completed: {command}\n{result}" if result else f"Program completed: {command}"
        except VmrunError as e:
            return f"Error running command: {e}"

    @mcp_server.tool()
    def vm_run_script(vm: str, interpreter: str, script_text: str, interactive: bool = False, timeout: int = 0) -> str:
        """Run an inline script in the guest VM.

        Args:
            vm: VM profile name from config
            interpreter: Script interpreter path (e.g. C:\\Windows\\System32\\cmd.exe, C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe, /bin/bash)
            script_text: The script content to execute
            interactive: If true, run in interactive desktop session (requires guest_user to match logged-in user)
            timeout: Timeout in seconds (0 = use default)
        """
        vm_config = get_vm(config, vm)
        run_timeout = timeout if timeout > 0 else default_timeout

        cmd_args = ['runScriptInGuest', vm_config['vmx']]
        if interactive:
            cmd_args.append('-interactive')
        cmd_args.extend([interpreter, script_text])
        guest_args = build_guest_args(vm_config, cmd_args)
        try:
            output = vmrun_exec(vmrun_path, guest_args, timeout=run_timeout)
            result = output.strip()
            return f"Script completed.\n{result}" if result else "Script completed."
        except VmrunError as e:
            return f"Error running script: {e}"

    @mcp_server.tool()
    def vm_list_processes(vm: str) -> str:
        """List running processes in the guest VM.

        Args:
            vm: VM profile name from config
        """
        vm_config = get_vm(config, vm)
        guest_args = build_guest_args(vm_config,
            ['listProcessesInGuest', vm_config['vmx']])
        try:
            output = vmrun_exec(vmrun_path, guest_args, timeout=default_timeout)
            return output.strip()
        except VmrunError as e:
            return f"Error listing processes: {e}"

    @mcp_server.tool()
    def vm_kill_process(vm: str, pid: int) -> str:
        """Kill a process in the guest VM by PID.

        Args:
            vm: VM profile name from config
            pid: Process ID to kill
        """
        vm_config = get_vm(config, vm)
        guest_args = build_guest_args(vm_config,
            ['killProcessInGuest', vm_config['vmx'], str(pid)])
        try:
            vmrun_exec(vmrun_path, guest_args, timeout=default_timeout)
            return f"Process {pid} killed in VM '{vm}'"
        except VmrunError as e:
            return f"Error killing process: {e}"

    @mcp_server.tool()
    def vm_capture_screen(vm: str, host_path: str) -> str:
        """Capture the guest VM screen to a file on the host.

        Args:
            vm: VM profile name from config
            host_path: Destination image file path on host (Windows format, e.g. C:\\temp\\screenshot.png)
        """
        vm_config = get_vm(config, vm)
        guest_args = build_guest_args(vm_config,
            ['captureScreen', vm_config['vmx'], host_path])
        try:
            vmrun_exec(vmrun_path, guest_args, timeout=default_timeout)
            return f"Screen captured to {host_path}"
        except VmrunError as e:
            return f"Error capturing screen: {e}"

    # --- Information ---

    @mcp_server.tool()
    def vm_get_ip(vm: str) -> str:
        """Get the IP address of the guest VM.

        Args:
            vm: VM profile name from config
        """
        vm_config = get_vm(config, vm)
        try:
            output = vmrun_exec(vmrun_path, ['getGuestIPAddress', vm_config['vmx'], '-wait'], timeout=default_timeout)
            ip = output.strip()
            return f"VM '{vm}' IP: {ip}"
        except VmrunError as e:
            return f"Error getting IP: {e}"

    @mcp_server.tool()
    def vm_read_variable(vm: str, var_type: str, name: str) -> str:
        """Read a variable from the VM state.

        Args:
            vm: VM profile name from config
            var_type: Variable type — one of: runtimeConfig, guestEnv, guestVar
            name: Variable name to read
        """
        vm_config = get_vm(config, vm)
        if var_type not in ('runtimeConfig', 'guestEnv', 'guestVar'):
            return f"Invalid var_type '{var_type}'. Must be: runtimeConfig, guestEnv, guestVar"
        try:
            output = vmrun_exec(vmrun_path, ['readVariable', vm_config['vmx'], var_type, name], timeout=default_timeout)
            return f"{var_type}.{name} = {output.strip()}"
        except VmrunError as e:
            return f"Error reading variable: {e}"

    mcp_server.run(transport="stdio")


if __name__ == "__main__":
    main()
