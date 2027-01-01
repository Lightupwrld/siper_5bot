"""Activate Telegram only after checking the production deployment."""
import hashlib
import hmac
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit
import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name('.env'),encoding='utf-8-sig')
token = os.environ['TELEGRAM_BOT_TOKEN'].strip()


def call(method,**params):
    try:
        result = requests.post('https://api.telegram.org/bot'+token+'/'+method,
                               json=params,timeout=25).json()
    except (requests.RequestException,ValueError):
        raise SystemExit('Telegram request failed.') from None
    if not result.get('ok'):
        raise SystemExit(f'Telegram rejected {method}.')
    return result['result']


if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Supply the https production domain or --disable.')
    if call('getMe')['username'].lower()!='siper_5bot':
        raise SystemExit('Unexpected bot identity.')
    if sys.argv[1]=='--disable':
        call('deleteWebhook')
        print('Webhook disabled. You can resume local polling.')
    else:
        domain=sys.argv[1].rstrip('/')
        parsed=urlsplit(domain)
        if parsed.scheme!='https' or parsed.path or not parsed.hostname.endswith('.vercel.app') or parsed.netloc!=parsed.hostname or parsed.query or parsed.fragment:
            raise SystemExit('Expected an HTTPS Vercel production origin.')
        url=domain+'/api/index'
        if requests.get(url,timeout=30).json().get('service')!='siper_5bot':
            raise SystemExit('Unexpected deployment.')
        secret=hmac.new(token.encode(),b'siper-5bot-webhook-v1',hashlib.sha256).hexdigest()
        if requests.post(url,json={},headers={'X-Telegram-Bot-Api-Secret-Token':secret},timeout=25).status_code!=200:
            raise SystemExit('Production token check failed.')
        call('setWebhook',url=url,secret_token=secret,max_connections=1,allowed_updates=['message'])
        if call('getWebhookInfo')['url']!=url:
            raise SystemExit('Webhook verification failed.')
        print('Webhook verified at',url)
