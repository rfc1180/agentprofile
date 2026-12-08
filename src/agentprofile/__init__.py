"""agentprofile — One-command profile switcher for AI coding agent and MCP configs."""

from .core import (
    DEFAULT_STORE_DIR,
    current_profile,
    default_targets,
    diff_profiles,
    list_profiles,
    save_profile,
    scan_plaintext_secrets,
    use_profile,
)

__all__ = [
    "DEFAULT_STORE_DIR",
    "current_profile",
    "default_targets",
    "diff_profiles",
    "list_profiles",
    "save_profile",
    "scan_plaintext_secrets",
    "use_profile",
]
__version__ = "0.1.0"
