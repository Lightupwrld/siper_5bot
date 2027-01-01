"""Run with TELEGRAM_BOT_TOKEN set in the environment."""
import asyncio
import csv
import io
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from PIL import Image,ImageOps
from telegram import ReplyKeyboardMarkup, BotCommand, Location
from copy import deepcopy
from wizard import TITLES, KEEP, CANCEL, answer, prompt, summary
from telegram.ext import Application,MessageHandler,filters
from telegram.error import TelegramError
from inputs import HEAD,PROMPTS,parse,template,upload,nasa,appliances,check
from engine import KINDS,run,describe

ROOT = Path('projects')
LOCK = asyncio.Lock()
busy = set()
MENU = ReplyKeyboardMarkup([['Generate','Review'],['Edit','Template'],['Pictures','Help']],resize_keyboard=True)


def steps(p):
    keys = ['name','site','load','sources']
    src = p.get('sources',[])
    if 'pv' in src or 'wind' in src:
        keys += ['weather']+[k for k in ('pv','wind') if k in src]+['battery','controller','inverter']
    if 'biogas' in src:
        keys += ['feed']
    return keys+[k for k in ('biogas','diesel','grid') if k in src]+['finance','limits','cases']


def missing(p,files):
    needed = ['load'] if p.get('load')=='csv' else []
    if p.get('weather')=='csv':
        if 'pv' in p['sources']:
            needed.extend(['solar','temp'])
        if 'wind' in p['sources']:
            needed.append('wind')
    return [HEAD[k] for k in needed if k not in files]


async def generate(msg,folder,p,files):
    try:
        from reports import export
        status = await msg.reply_text('Queued for simulation…')
        async with LOCK:
            data = {k:np.array(v) for k,v in files.items()}
            if p['load']!='csv':
                data['load'] = appliances(p['load'],p['site'][3])
            if p.get('weather')=='nasa':
                await status.edit_text('Fetching NASA POWER hourly data…')
                data.update(await asyncio.to_thread(nasa,p['site']))
            await status.edit_text('Simulating base and sensitivity cases…')
            counts = [0,0]
            def progress(i,n):
                counts[:] = i,n
            job = asyncio.create_task(asyncio.to_thread(run,p,data,progress))
            last = 0
            while not job.done():
                await asyncio.wait([job],timeout=3)
                if not job.done() and last!=counts[0]:
                    last = counts[0]
                    await status.edit_text(f'Completed {last} / {counts[1]} trials')
            results = await job
            await status.edit_text(f'{counts[1]} trials complete. Drawing charts and writing Excel…')
            with TemporaryDirectory() as tmp:
                paths = await asyncio.to_thread(export,p,data,results,Path(tmp),folder)
                for path in paths:
                    with path.open('rb') as f:
                        await msg.reply_document(f,filename=path.name,write_timeout=120)
            ok,d,v = results[0][1][0]
            verdict = (f'{describe(d)}\nNPC NGN {v[0]:,.2f} · COE NGN {v[1]:,.3f}/kWh'
                       if ok else 'No feasible base design. Review constraints and search sizes.')
            await status.edit_text('Preliminary estimate\n'+verdict)
    except Exception as exc:
        logging.exception('Generation failed')
        reason = str(exc)[:300] if isinstance(exc,ValueError) else 'Check NASA availability, inputs and connection. See local log.'
        await msg.reply_text('Generation failed. '+reason,reply_markup=MENU)
    finally:
        busy.discard(msg.chat_id)


async def handle(update,ctx,*,workspace=None,enqueue=None):
    msg = update.effective_message
    uid = msg.chat_id
    if uid in busy:
        await msg.reply_text('Generation in progress. Wait for completion before editing.')
        return
    folder = workspace if workspace is not None else ROOT/str(uid)
    folder.mkdir(parents=True,exist_ok=True)
    path = folder/'project.json'
    state = json.loads(path.read_text('utf8')) if path.exists() else dict(raw={},files={})
    raw,files = state['raw'],state['files']
    def save():
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(state),'utf8')
        tmp.replace(path)
    def project():
        all_inputs = {k:parse(k,v) for k,v in raw.items()}
        return {k:all_inputs[k] for k in steps(all_inputs) if k in raw}
    p = project()
    s = (msg.text or '').strip()
    cmd = s.lower().lstrip('/')
    try:
        if cmd=='help':
            await msg.reply_text('Answer one question at a time. /start resumes your current question. /edit replaces a section. /review shows saved answers. /template downloads the hourly CSV. Remove unused columns before uploading. /pictures adds photos. /generate runs the study. Use count 0 for optional models, including battery, controller and inverter for AC-only alternatives.')
            return
        if cmd=='template':
            check('site' in p,'Enter location and year first.')
            await msg.reply_document(template(p['site'][3]),filename='hourly.csv')
            return
        if cmd=='review':
            body = '\n\n'.join(summary(k,raw[k]) for k in p) or 'No completed sections yet.'
            if files:
                body+='\nUploaded series: '+', '.join(files)
            for i in range(0,len(body),3500):
                await msg.reply_text(body[i:i+3500])
            return
        if cmd=='edit':
            state.pop('draft',None)
            state['field']='edit'
            save()
            names=[TITLES[k] for k in steps(p)]
            await msg.reply_text('Choose a section to replace. /start resumes setup.',reply_markup=ReplyKeyboardMarkup(
                [names[i:i+2] for i in range(0,len(names),2)]+[['/start']],resize_keyboard=True))
            return
        if cmd=='pictures':
            await msg.reply_text('Send a Telegram photo you may use. Caption it with the component type, e.g. pv. One photo per type. Types: '+', '.join(KINDS))
            return
        if msg.photo:
            key = (msg.caption or '').strip().lower()
            check(key in KINDS,'Caption must be a component type.')
            buf = await (await msg.photo[-1].get_file()).download_as_bytearray()
            with Image.open(io.BytesIO(buf)) as im:
                im.thumbnail((800,600))
                ImageOps.exif_transpose(im).convert('RGB').save(folder/(key+'.jpg'))
            await msg.reply_text('Photo saved for '+key)
            return
        if msg.document:
            check('site' in p and (msg.document.file_size or 0)<5_000_000,'Enter site first. CSV limit 5 MB.')
            data = upload(await (await msg.document.get_file()).download_as_bytearray(),p['site'][3])
            files.update({k:v.tolist() for k,v in data.items()})
            await msg.reply_text('Validated '+', '.join(data))
        elif cmd=='start':
            if state.get('field')=='edit':
                state.pop('field')
            await msg.reply_text('siper_5bot · Preliminary feasibility study\nYour progress and photos are saved. Use /edit to change a section or /help for instructions.')
        elif cmd!='generate':
            field = state.get('field')
            if field=='edit':
                key=next((k for k in steps(p) if cmd in (k,TITLES[k].lower())),None)
                check(key,'Choose a listed section.')
                state['field']=key
                if key in raw:
                    await msg.reply_text('Current entry\n'+summary(key,raw[key])[:3000])
            elif field in PROMPTS:
                draft=deepcopy(state.get('draft',{}))
                loc=getattr(msg,'location',None)
                if not isinstance(loc,Location):
                    loc=None
                if s in (KEEP,CANCEL) and field in raw:
                    state.pop('field')
                    state.pop('draft',None)
                else:
                    # Existing users can still paste complete legacy rows.
                    legacy=not draft and ('|' in s or (field=='sources' and s.lower()!='wind' and
                           set(s.lower().split())<=set(('pv','wind','diesel','grid','biogas')) and
                           (' ' in s or s=='pv')) or (field=='weather' and cmd in ('nasa','csv')) or
                           (field=='cases' and cmd=='default') or (field=='battery' and cmd=='off'))
                    try:
                        value=s if legacy else await answer(field,draft,s,loc)
                        if value is not None:
                            parsed=parse(field,value)
                    except ValueError as exc:
                        question,keys=prompt(state)
                        reason=str(exc)
                        if reason.startswith('could not convert'):
                            reason='Enter a number without units or currency symbols.'
                        await msg.reply_text(reason[:180]+'\n\n'+question,reply_markup=keys)
                        return
                    if value is None:
                        state['draft']=draft
                    else:
                        if field=='site' and parsed!=p.get('site'):
                            files.clear()
                        raw[field]=value
                        state.pop('field')
                        state.pop('draft',None)
                        p=project()
            else:
                await msg.reply_text('Use /edit to change inputs or /start to resume.')
        field = state.get('field') or next((k for k in steps(p) if k not in p),None)
        state['field']=field
        save()
        if field in PROMPTS:
            question,keys=prompt(state)
            await msg.reply_text(question,reply_markup=keys)
        elif field=='edit':
            await msg.reply_text('Select a section or /start.')
        elif missing(p,files):
            await msg.reply_text('Upload CSV with timestamp and '+', '.join(missing(p,files))+'. Use /template and delete unused columns.',reply_markup=MENU)
        elif cmd=='generate':
            if enqueue is not None:
                enqueue(msg,folder,p,files)
                return
            busy.add(uid)
            ctx.application.create_task(generate(msg,folder,p,files))
        else:
            await msg.reply_text('Ready for '+p['name']+'. Review assumptions or generate preliminary estimates.',reply_markup=MENU)
    except (ValueError, csv.Error, OSError, TelegramError) as exc:
        await msg.reply_text('Please retry. '+str(exc)[:300]+'\n/start repeats the prompt.')


async def setup(app):
    await app.bot.set_my_commands([BotCommand(k,k.title()) for k in
        'start help edit review template pictures generate'.split()])


if __name__=='__main__':
    from dotenv import load_dotenv
    from getpass import getpass
    import sys
    load_dotenv(Path(__file__).with_name('.env'), encoding='utf-8-sig')
    token = os.getenv('TELEGRAM_BOT_TOKEN')
    if not token and sys.stdin.isatty():
        token = getpass('BotFather token for @siper_5bot: ').strip()
    if not token:
        raise SystemExit('Set TELEGRAM_BOT_TOKEN in .env beside bot.py.')
    asyncio.set_event_loop(asyncio.new_event_loop())
    app = Application.builder().token(token).post_init(setup).build()
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & ~filters.UpdateType.EDITED_MESSAGE,handle))
    app.run_polling()
