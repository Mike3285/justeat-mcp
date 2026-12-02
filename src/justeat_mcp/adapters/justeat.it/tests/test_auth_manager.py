import asyncio
import base64
import json
import time
import httpx
from justeat_mcp.adapters.justeat_it.auth_manager import fresh_cookies, remaining_seconds
from justeat_mcp.adapters.justeat_it.auth import read_cookies
from justeat_mcp.adapters.justeat_it.browser_worker import saved_orders


def jwt(exp, sub='u'):
    return 'x.'+base64.urlsafe_b64encode(json.dumps({'iss':'i','sub':sub,'exp':exp}).encode()).decode().rstrip('=')+'.x'


def test_refresh_and_persistence(tmp_path,monkeypatch):
    path=tmp_path/'cookies.json'; old={'je-at':jwt(0),'je-rt':'old','je-auser':'anon','activeAddress':'keep'}
    path.write_text(json.dumps(old)); path.chmod(0o600); monkeypatch.setenv('JE_COOKIE_FILE',str(path))
    token=jwt(int(time.time())+3600); calls=[]
    def handler(req):
        calls.append(req); assert str(req.url)=='https://auth.justeat.it/connect/token'
        assert b'grant_type=refresh_token' in req.content
        return httpx.Response(200,json={'access_token':token,'refresh_token':'new'})
    async def go():
        a=await fresh_cookies(transport=httpx.MockTransport(handler)); b=await fresh_cookies(transport=httpx.MockTransport(handler))
        assert a==b==read_cookies(); assert a['je-rt']=='new' and a['activeAddress']=='keep'; assert remaining_seconds(a)>120
    asyncio.run(go()); assert len(calls)==1; assert path.stat().st_mode & 0o077==0


def test_saved_orders():
    d=saved_orders({'basket_id':'test-v1','restaurant_id':'123','restaurant_slug':'pizza-test'})
    assert d['123']['basketId']=='test-v1' and d['123']['status']=='created'
