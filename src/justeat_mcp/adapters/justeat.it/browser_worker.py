"""Dedicated local browser process. Automates only the transition from menu to review."""
from __future__ import annotations
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .auth import read_cookies

ORIGIN='https://www.justeat.it'
API='i18n.api.just-eat.io'


def saved_orders(job):
    rid=str(job['restaurant_id']); bid=job['basket_id']; slug=job['restaurant_slug']
    if not re.fullmatch(r'\d+',rid) or not re.fullmatch(r'[A-Za-z0-9_-]{1,160}',bid) or not re.fullmatch(r'[A-Za-z0-9._~-]+',slug):
        raise ValueError('Invalid basket reference')
    return {rid:{'basketId':bid,'basketExpirationDate':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),
                 'restaurantSeoName':slug,'shippingType':'delivery','status':'created','isReserved':False}}


def run(job_path):
    folder=job_path.parent
    def report(**data):
        temp=folder/'result.tmp'; temp.write_text(json.dumps(data)); temp.replace(folder/'result.json')
    opened=False
    try:
        job=json.loads(job_path.read_text()); job_path.unlink()
        orders=saved_orders(job)
        from camoufox.sync_api import Camoufox
        cookies=read_cookies()
        if job.get('guest_session'):
            cookies = {name: cookies[name] for name in ('je-auser', 'activeAddress') if cookies.get(name)}
        with Camoufox(headless=False) as browser:
            opened=True
            context=browser.new_context()
            context.add_cookies([{'name':name,'value':value,'domain':'.justeat.it','path':'/','secure':True} for name,value in cookies.items() if value])
            # Set the validated local storage before the site's own JavaScript starts.
            context.add_init_script(script='''(() => { if (location.origin === %s && !sessionStorage.getItem('je_mcp_seeded')) { localStorage.setItem('savedOrders', JSON.stringify(%s)); sessionStorage.setItem('je_mcp_seeded','1'); } })();''' % (json.dumps(ORIGIN),json.dumps(orders)))
            page=context.new_page()
            seen={'basket':False,'checkout':False,'auth':False}
            bid=job['basket_id']; slug=job['restaurant_slug']
            def response(r):
                u=urlsplit(r.url)
                if u.scheme!='https' or u.netloc!=API or r.status!=200: return
                if u.path==f'/basket/{bid}' and r.request.method=='GET':
                    # Confirm the reference in the actual server response, not merely the URL.
                    try: seen['basket']=r.json().get('BasketId')==bid
                    except Exception: pass
                if u.path==f'/checkout/it/{bid}/options' and r.request.method=='GET': seen['checkout']=True
                if u.path=='/applications/international/consumer/me' and r.request.method=='GET':
                    try:
                        profile=r.json(); seen['auth']=bool(profile.get('ConsumerStatus') and profile.get('Email'))
                    except Exception: pass
            page.on('response',response)
            menu=f'{ORIGIN}/restaurants-{slug}/menu'
            status='manual_menu_review_required'
            try:
                page.goto(menu,wait_until='domcontentloaded',timeout=20000)
                # Wait briefly for the normal frontend basket retrieval; never guess a checkout target.
                end=time.monotonic()+8
                while time.monotonic()<end and not seen['basket']:
                    page.wait_for_timeout(250)
                if seen['basket'] and urlsplit(page.url).netloc=='www.justeat.it' and urlsplit(page.url).path==urlsplit(menu).path:
                    # Only the menu's known navigation control, never a button on checkout.
                    for qa in ('go-to-checkout-button','checkout-button'):
                        locator=page.locator(f'[data-qa="{qa}"]:visible')
                        if locator.count()==1 and locator.is_enabled():
                            locator.click(timeout=3000); break
                    end=time.monotonic()+8
                    while time.monotonic()<end and not (seen['checkout'] and urlsplit(page.url).path.rstrip('/')=='/checkout'):
                        page.wait_for_timeout(250)
                verified=(seen['basket'] and seen['checkout'] and urlsplit(page.url).scheme=='https' and urlsplit(page.url).netloc=='www.justeat.it' and urlsplit(page.url).path.rstrip('/')=='/checkout')
                if verified: status='checkout_opened'
                elif seen['basket']: status='basket_review_opened'
                report(browser_opened=True,browser_checkout_verified=verified,browser_basket_link_verified=seen['basket'],
                       browser_auth_observed=seen['auth'],browser_status=status,requires_human_action=True)
            except Exception:
                report(browser_opened=True,browser_checkout_verified=False,browser_status='manual_browser_review_required',requires_human_action=True)
            # No automated clicks or navigation after this point. Keep the GUI alive until user closes it.
            while browser.is_connected() and not page.is_closed():
                time.sleep(.5)
                # Dispatch Playwright events without acting on the page.
                try: page.wait_for_timeout(50)
                except Exception: break
    except Exception:
        report(browser_opened=opened,browser_checkout_verified=False,browser_status='worker_failed',requires_human_action=True)


if __name__=='__main__':
    run(Path(sys.argv[1]))
