"""Spawn one local headed browser; no arbitrary navigation or browser control tool."""
from __future__ import annotations
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from justeat_mcp.browser import browser_environment


async def open_browser(basket):
    if os.getenv('JE_BROWSER_ENABLED', 'true').lower() not in ('1','true','yes'):
        return {'browser_opened':False,'browser_checkout_verified':False,'browser_status':'disabled'}
    env = await asyncio.to_thread(browser_environment)
    if sys.platform.startswith('linux') and not (env.get('DISPLAY') or env.get('WAYLAND_DISPLAY')):
        return {'browser_opened':False,'browser_checkout_verified':False,'browser_status':'no_local_display'}
    folder = Path(tempfile.mkdtemp(prefix='je-handoff-'))
    job = folder / 'job.json'
    fd = os.open(job, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd,'w') as stream:
        json.dump({k:basket[k] for k in ('basket_id','restaurant_id','restaurant_slug','guest_session')},stream)
    try:
        proc = subprocess.Popen([sys.executable,'-m','justeat_mcp.adapters.justeat_it.browser_worker',str(job)],
            start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    except OSError:
        job.unlink(missing_ok=True); folder.rmdir()
        return {'browser_opened':False,'browser_checkout_verified':False,'browser_status':'launch_failed'}
    result = folder / 'result.json'
    for _ in range(90):
        if result.exists():
            try:
                return json.loads(result.read_text())
            except (OSError,ValueError): pass
        if proc.poll() is not None:
            return {'browser_opened':False,'browser_checkout_verified':False,'browser_status':'worker_exited'}
        await asyncio.sleep(.5)
    return {'browser_opened':None,'browser_checkout_verified':False,'browser_status':'worker_started_not_verified','requires_human_action':True}
