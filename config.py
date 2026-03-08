import json
import os
import re
import sys


def expand_env_vars(value):
    """Expand ${VAR} references in a string value."""
    if not isinstance(value, str):
        return value
    def replacer(match):
        var_name = match.group(1)
        env_val = os.environ.get(var_name)
        if env_val is None:
            print(f"Warning: environment variable {var_name} not set", file=sys.stderr)
            return match.group(0)
        return env_val
    return re.sub(r'\$\{([^}]+)\}', replacer, value)


def expand_recursive(obj):
    """Recursively expand env vars in all string values."""
    if isinstance(obj, str):
        return expand_env_vars(obj)
    elif isinstance(obj, dict):
        return {k: expand_recursive(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [expand_recursive(v) for v in obj]
    return obj


def load_config(config_path):
    """Load and validate config file, expanding env vars."""
    with open(config_path, 'r') as f:
        raw = json.load(f)

    config = expand_recursive(raw)

    if 'vmrun_path' not in config:
        raise ValueError("Config missing 'vmrun_path'")
    if 'vms' not in config or not config['vms']:
        raise ValueError("Config missing 'vms' or empty")

    for name, vm in config['vms'].items():
        if 'vmx' not in vm:
            raise ValueError(f"VM '{name}' missing 'vmx' path")

    config.setdefault('default_timeout', 120)
    return config


def get_vm(config, vm_name):
    """Look up a VM profile by name. Raises ValueError if not found."""
    if vm_name not in config['vms']:
        available = ', '.join(config['vms'].keys())
        raise ValueError(f"Unknown VM '{vm_name}'. Available: {available}")
    return config['vms'][vm_name]
