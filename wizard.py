"""Guided entry. Only completed sections are committed to the calculation model."""
import asyncio
from datetime import datetime
import requests
from telegram import KeyboardButton, ReplyKeyboardMarkup
from inputs import parse, check, num, integer, label
from engine import KINDS

TITLES = dict(name='Project name', site='Location', load='Electricity use',
              sources='Energy sources', weather='Weather data', pv='Solar PV',
              wind='Wind', battery='Battery', controller='Controller',
              inverter='Inverter', feed='Feedstock', biogas='Biogas',
              diesel='Diesel', grid='Grid', finance='Finances',
              limits='Reliability', cases='Sensitivity')
SOURCES = ['pv','wind','biogas','diesel','grid']
SHARE = '📍 Share location'
MANUAL = 'Enter coordinates'
BACK = '← Back'
NEXT = 'Continue'
ADD = 'Add another'
DONE = 'Finish list'
USE = 'Use this location'
SEARCH = 'Search again'
CSV = 'Upload CSV'
DEFAULT = 'Use default cases'
OFF = 'No battery'
KEEP = 'Keep current'
CURVE = 'Finish curve'
POINT = 'Add curve point'
CANCEL = 'Cancel edit'


def summary(k,raw):
    title=TITLES[k]
    if k=='sources':
        return title+'\n'+', '.join(TITLES[x] for x in parse(k,raw))
    if k=='site':
        name,lat,lon,year=parse(k,raw)
        return f'{title}\n{name} · {lat}°, {lon}° · {year}'
    if k=='cases' and raw.lower()=='default':
        return title+'\nDefault cases (+10% demand, +20% prices, −10% sunshine)'
    if k in ('name','weather') or raw.lower() in ('off','csv'):
        return title+'\n'+raw
    fields = dict(load=['Appliance','W','Units','Start hour','Hours/day'],
                  finance=['Years','Discount %','Inflation %'],
                  limits=['Unmet % max','Renewable % min'],
                  feed=['kg/day','m³/kg','kWh/m³'],
                  cases=['Demand factor','Price factor','Sun factor'])
    extras = dict(pv=['%/°C','Rise °C'],wind=['Curve m/s to kW'],battery=['Max kW'],
                  grid=['NGN/kWh','kg CO₂e/kWh'],biogas=['NGN/m³','kg CO₂e/m³'],
                  diesel=['NGN/L','kg CO₂e/L','kWh/L'])
    labels=fields.get(k,['Model','kWh' if k=='battery' else 'kW','Counts','Capital NGN',
        'Replacement NGN','Maintenance NGN/year','Years','Efficiency %']+extras.get(k,[]))
    return title+'\n'+'\n'.join(' · '.join(f'{key} {value.strip()}' for key,value in
        zip(labels,row.split('|'))) for row in raw.splitlines())


def lookup(query):
    """Only send the town name to the search service."""
    town,_,region = query.partition(',')
    check(len(town.strip())>=2,'Type at least two letters of the town name.')
    try:
        response = requests.get('https://geocoding-api.open-meteo.com/v1/search',
            params={'name':town.strip(),'count':20,'language':'en'},timeout=5)
        response.raise_for_status()
        matches=[]
        for item in response.json().get('results',[]):
            parts = [item.get(k) for k in ('name','admin1','country')]
            title = ', '.join(dict.fromkeys(x for x in parts if x))
            if region.strip().casefold() not in title.casefold() and region.strip().upper()!=item.get('country_code'):
                continue
            matches.append([title[:50],str(num(item['latitude'],-90,90)),str(num(item['longitude'],-180,180))])
        return matches[:5]
    except (requests.RequestException,KeyError,TypeError,ValueError):
        raise ValueError('Search is unavailable. Retry or choose Enter coordinates.') from None


def positive(x):
    return num(x,.000001)


def percent(x):
    return num(x,0,100)


def counts(x):
    for part in x.split(','):
        integer(part,0)


def questions(k):
    if k in KINDS:
        rating = 'usable capacity in kWh' if k=='battery' else 'rated power in kW'
        efficiency = dict(pv='PV output retained after other losses, excluding temperature',
                          wind='Wind output retained after other losses',
                          battery='Round-trip efficiency').get(k,'Efficiency')
        items = [('What is the model name?',label),
                 (f'What is one unit’s {rating}?',positive),
                 ('Which quantities should I test? Send a number or a comma-separated list. Include 0 to allow omission.',counts),
                 ('Purchase and installation cost per unit (NGN)?',num),
                 ('Replacement cost per unit (NGN)?',num),
                 ('Annual maintenance per unit (NGN/year)?',num),
                 ('Service life in whole years?',integer),
                 (efficiency+' (%)?',lambda x:num(x,.001,100))]
        extras = dict(pv=[('PV temperature coefficient (%/°C)?',lambda x:num(x,-10,10)),
                           ('Cell temperature rise at 1,000 W/m² (°C)?',num)],
                      battery=[('Maximum charge and discharge power per unit (kW)?',positive)],
                      grid=[('Grid tariff (NGN/kWh)?',num),('Grid emissions (kg CO₂e/kWh purchased)?',num)],
                      diesel=[('Fuel price (NGN/L)?',num),('Emissions (kg CO₂e/L)?',num),
                              ('Diesel heating value (kWh/L)?',positive)],
                      biogas=[('Gas price (NGN/m³)?',num),('Emissions (kg CO₂e/m³)?',num)])
        return items+extras.get(k,[])
    return {
        'name':[('What is your project name?',label)],
        'load':[('What appliance do you want to add? You can also upload an hourly load file.',label),
                ('Power of one appliance (W)?',positive),('How many are running?',integer),
                ('When do they start? Enter a whole hour from 0 to 23 in local solar time.',lambda x:integer(x,0,23)),
                ('How many hours do they run each day? Decimals are allowed.',lambda x:num(x,.000001,24))],
        'finance':[('Project lifetime in whole years?',lambda x:integer(x,1,100)),
                   ('Annual nominal discount rate (%)?',percent),('Annual inflation rate (%)?',percent)],
        'limits':[('Maximum share of demand allowed to go unmet (%)?',percent),
                  ('Minimum renewable share of served energy (%)?',percent)],
        'feed':[('How much feedstock is available each day (kg/day)?',num),
                ('Gas yield (m³/kg of feedstock)?',num),('Gas heating value (kWh/m³)?',positive)],
        'cases':[('Demand multiplier? Enter 1 for unchanged demand. The default set tests +10% demand, +20% prices and −10% sunshine separately.',lambda x:num(x,.001,100)),
                 ('Fuel and grid price multiplier? Enter 1 for unchanged prices.',lambda x:num(x,0,100)),
                 ('Solar irradiance multiplier? Enter 1 for unchanged sunshine.',lambda x:num(x,0,100))]
    }[k]


def choices(d):
    return [f'{i}. {r[0]}' for i,r in enumerate(d.get('matches',[]),1)]


def location_prompt(d):
    if 'site' in d:
        name,lat,lon=d['site']
        if d.get('confirmed'):
            year=datetime.now().year
            return f'{name}\nWhich completed weather year should I use? You can also type a year.',[[str(year-i) for i in (1,2,3)]]
        return f'{name}\nLatitude {lat}°   Longitude {lon}°\nIs this the project site?',[[USE],[SEARCH,MANUAL]]
    if 'matches' in d:
        return 'Which location matches your site?\nOpen-Meteo / GeoNames',[[x] for x in choices(d)]+[[SEARCH,MANUAL]]
    if 'manual' in d:
        return ['What is the site name?','Latitude in degrees (−90 to 90)?','Longitude in degrees (−180 to 180)?'][len(d['manual'])],[]
    return ('Where is your project? Type a town and country, for example Lagos, Nigeria. Town searches use Open-Meteo. Share your current location only if you’re on site.',
            [[KeyboardButton(SHARE,request_location=True)],[MANUAL]])


async def site_answer(d,s,loc):
    if loc is not None:
        d.clear()
        d['site']=['Shared location',str(num(loc.latitude,-90,90)),str(num(loc.longitude,-180,180))]
    elif s==SEARCH:
        d.clear()
    elif s==MANUAL:
        d.clear()
        d['manual']=[]
    elif d.get('confirmed'):
        integer(s,1981,datetime.now().year-1)
        return '|'.join(d['site']+[s])
    elif 'site' in d:
        check(s==USE,'Confirm the location or search again.')
        d['confirmed']=True
    elif 'manual' in d:
        a=d['manual']
        if not a:
            label(s)
        else:
            limit=90*len(a)
            num(s,-limit,limit)
        a.append(s)
        if len(a)==3:
            d['site']=a.copy()
    elif s in choices(d):
        d['site']=d['matches'][choices(d).index(s)]
    else:
        matches=await asyncio.to_thread(lookup,label(s))
        check(matches,'No results. Try a nearby town or enter coordinates.')
        d['matches']=matches


def headline(k,d):
    if k=='site':
        return location_prompt(d)
    if k=='sources':
        selected=d.get('selected',[])
        buttons=[('✓ ' if key in selected else '')+TITLES[key] for key in SOURCES]
        return 'Choose one or more sources. Tap again to remove a selection.',[buttons[:2],buttons[2:4],buttons[4:],[NEXT]]
    if k=='weather':
        return 'Where should the hourly weather data come from? NASA receives the site coordinates and year.',[['NASA POWER',CSV]]
    if d.get('finished'):
        return f"Added {len(d['rows'])}. Add another entry or finish this list.",[[ADD,DONE]]
    a=d.get('answers',[])
    if k=='wind' and len(a)==8:
        if d.get('point_done'):
            return 'Curve point saved. Output is zero outside the curve.',[[POINT,CURVE]]
        if 'speed' in d:
            return f"Power at {d['speed']} m/s (kW)?",[]
        return 'Wind speed for the next power curve point (m/s)? Use increasing speeds.',[]
    q=questions(k)
    buttons=[]
    if not a and not d.get('rows'):
        button={'load':CSV,'battery':OFF,'cases':DEFAULT}.get(k)
        if button:
            buttons=[[button]]
    return f'{len(a)+1}/{len(q)}   {q[len(a)][0]}',buttons


def prompt(state):
    k=state['field']
    d=state.get('draft',{})
    text,rows=headline(k,d)
    if d:
        rows.append([BACK])
    if k in state['raw']:
        if not d:
            rows.append([KEEP])
        rows.append([CANCEL])
    elif not d and k!='name':
        rows.append(['/edit'])
    if k=='site' and state['files']:
        text+='\nChanging the site or year clears uploaded hourly data.'
    return TITLES[k]+'\n'+text,ReplyKeyboardMarkup(rows or [['/help']],resize_keyboard=True)


def undo(d):
    if d.pop('confirmed',False):
        return
    if d.pop('site',None):
        if 'manual' in d:
            d['manual'].pop()
    elif 'manual' in d:
        if d['manual']:
            d['manual'].pop()
        else:
            d.clear()
    elif d.get('selected'):
        d['selected'].pop()
    elif d.pop('finished',False):
        a=d['rows'].pop().split('|')
        if len(a)==9 and ':' in a[-1]:
            d['points']=a.pop().split(',')
            d['point_done']=True
        else:
            a.pop()
        d['answers']=a
    elif d.pop('point_done',False):
        d['speed']=d['points'].pop().split(':')[0]
    elif 'speed' in d:
        d.pop('speed')
    elif d.get('points'):
        d['point_done']=True
    elif d.get('answers'):
        d['answers'].pop()
    elif d.get('rows'):
        d['finished']=True
    else:
        d.clear()
    for key in list(d):
        if d[key]==[] and key!='manual':
            del d[key]


async def answer(k,d,s,loc=None):
    if s==BACK:
        undo(d)
        return
    if loc is None:
        check(s and '\n' not in s and '|' not in s,'Send one answer at a time.')
    if k=='site':
        return await site_answer(d,s,loc)
    check(loc is None,'Share a pin during the Location step.')
    if k=='sources':
        selected=d.setdefault('selected',[])
        if s==NEXT:
            check(selected,'Select at least one source.')
            return ' '.join(selected)
        key=next((key for key in SOURCES if TITLES[key].lower()==s.removeprefix('✓ ').lower()),None)
        check(key,'Tap a source or Continue.')
        selected.remove(key) if key in selected else selected.append(key)
        return
    if k=='weather':
        check(s in ('NASA POWER',CSV),'Choose a data source.')
        return 'nasa' if s=='NASA POWER' else 'csv'
    if d.get('finished'):
        if s==DONE:
            return '\n'.join(d['rows'])
        check(s==ADD,'Choose Add another or Finish list.')
        d.pop('finished')
        return
    a=d.setdefault('answers',[])
    if not a and not d.get('rows'):
        shortcut={('battery',OFF):'off',('load',CSV):'csv',('cases',DEFAULT):'default'}.get((k,s))
        if shortcut:
            return shortcut
    q=questions(k)
    if k=='wind' and len(a)==8:
        points=d.setdefault('points',[])
        if d.get('point_done'):
            if s==POINT:
                d.pop('point_done')
                return
            check(s==CURVE and len(points)>=2,'Add at least two curve points.')
            a.append(','.join(points))
        elif 'speed' in d:
            num(s,0,float(a[1]))
            points.append(d.pop('speed')+':'+s)
            d['point_done']=True
            return
        else:
            speed=num(s)
            check(not points or speed>float(points[-1].split(':')[0]),'Enter a higher speed than the previous point.')
            d['speed']=s
            return
    else:
        if k in KINDS and not a:
            check(all(row.split('|')[0]!=s for row in d.get('rows',[])),'Choose a different model name.')
        if k in KINDS and len(a)==2:
            s=','.join(s.replace(',',' ').split())
        q[len(a)][1](s)
        a.append(s)
        if len(a)<len(q) or k=='wind':
            return
    row='|'.join(a)
    parse(k,row)
    if k in KINDS or k in ('load','cases'):
        rows=d.get('rows',[])+[row]
        d.clear()
        d.update(rows=rows,finished=True)
        return
    return row
