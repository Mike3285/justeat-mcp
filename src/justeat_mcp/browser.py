"""Discover the local graphical session for headed browser workers."""
import os
import subprocess
import sys


def browser_environment():
    env = os.environ.copy()
    if not sys.platform.startswith('linux') or env.get('DISPLAY') or env.get('WAYLAND_DISPLAY'):
        return env
    runtime = env.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
    env.setdefault('XDG_RUNTIME_DIR', runtime)
    env.setdefault('DBUS_SESSION_BUS_ADDRESS', f'unix:path={runtime}/bus')
    try:
        result = subprocess.run(['systemctl', '--user', 'show-environment'], env=env,
                                capture_output=True, text=True, timeout=3, check=True)
    except (OSError, subprocess.SubprocessError):
        return env
    allowed = {'DISPLAY', 'WAYLAND_DISPLAY', 'XAUTHORITY', 'XDG_RUNTIME_DIR',
               'DBUS_SESSION_BUS_ADDRESS', 'XDG_SESSION_TYPE'}
    for line in result.stdout.splitlines():
        key, separator, value = line.partition('=')
        if separator and key in allowed and value and not env.get(key):
            env[key] = value
    return env

