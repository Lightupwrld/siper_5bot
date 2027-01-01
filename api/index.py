"""Vercel ASGI entrypoint. Configure Telegram max_connections=1."""
import base64
import hashlib
import hmac
import json
import os
import tempfile
import time
from contextlib import AsyncExitStack
from pathlib import Path

os.environ.setdefault('MPLCONFIGDIR', '/tmp/siper-mpl')
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from telegram import Bot, Update
from vercel import blob
from bot import handle, generate
from engine import KINDS

TOKEN = os.getenv('TELEGRAM_BOT_TOKEN','').strip()
SECRET = hmac.new(TOKEN.encode(),b'siper-5bot-webhook-v1',hashlib.sha256).hexdigest()
NAMES = ['project.json']+[k+'.jpg' for k in KINDS]


async def restore(prefix,folder):
    versions = [x.pathname async for x in blob.query_blobs(prefix=prefix)]
    if not versions:
        return [], []
    record = await blob.get_blob(max(versions),access='private')
    state = json.loads(record.body)
    for name in NAMES:
        if name in state['files']:
            (folder/name).write_bytes(base64.b64decode(state['files'][name]))
    return versions,state['recent']


async def persist(prefix,folder,versions,recent):
    files = {name:base64.b64encode((folder/name).read_bytes()).decode()
             for name in NAMES if (folder/name).is_file()}
    data = json.dumps(dict(files=files,recent=recent[-32:])).encode()
    await blob.put_blob(prefix+str(time.time_ns())+'.json',data,access='private')
    for old in versions:
        await blob.delete_blob(old)


async def background(stack,args):
    async with stack:
        await generate(*args)


async def endpoint(request):
    if request.method=='GET':
        return JSONResponse({'service':'siper_5bot','status':'online'})
    if not TOKEN:
        return Response(status_code=503)
    supplied = request.headers.get('x-telegram-bot-api-secret-token','')
    if not hmac.compare_digest(supplied.encode(),SECRET.encode()):
        return Response(status_code=403)
    payload = await request.json()
    message = payload.get('message',{})
    if message.get('chat',{}).get('type')!='private':
        return Response(status_code=200)
    chat = int(message['chat']['id'])
    prefix = f'projects/{chat}/'
    async with AsyncExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        versions,recent = await restore(prefix,folder)
        if payload['update_id'] in recent:
            return Response(status_code=200)
        bot = await stack.enter_async_context(Bot(TOKEN))
        update = Update.de_json(payload,bot)
        pending = []
        await handle(update,None,workspace=folder,enqueue=lambda *args:pending.append(args))
        await persist(prefix,folder,versions,recent+[update.update_id])
        if pending:
            return Response(status_code=200,background=BackgroundTask(background,stack.pop_all(),pending[0]))
        return Response(status_code=200)


app = Starlette(routes=[Route('/',endpoint,methods=['GET','POST']),
                        Route('/api/index',endpoint,methods=['GET','POST']),
                        Route('/api',endpoint,methods=['GET','POST'])])
