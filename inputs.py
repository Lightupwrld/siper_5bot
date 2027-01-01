import csv
import io
import math
from datetime import datetime, timedelta
import numpy as np
import requests
from engine import KINDS, SOURCES

HEAD = {'solar':'solar_W_m2','wind':'wind_m_s','temp':'temperature_C','load':'load_kW'}
BASE = 'Model name | unit rating | counts separated by commas | capital NGN | replacement NGN | maintenance NGN/year | life years | efficiency %'
EXTRA = {
'pv':' | temperature coefficient %/C | cell rise C at 1000 W/m2. Efficiency here is retained output after other losses.',
'wind':' | curve as m/s:kW pairs separated by commas, increasing speeds. Zero outside curve. Efficiency is retained output.',
'battery':' | max charge/discharge kW per unit. Rating in usable kWh, efficiency is round-trip.',
'grid':' | tariff NGN/kWh | kg CO2e/kWh purchased',
'biogas':' | NGN/m3 gas | kg CO2e/m3',
'diesel':' | NGN/L | kg CO2e/L | heating value kWh/L'}
PROMPTS = {
'name':'Project name',
'site':'Location name | latitude degrees | longitude degrees | completed calendar year. Use local solar time for all hours.',
'load':'One appliance per line. Name | power W | quantity | start hour 0-23 | duration hours (may be fractional). Repeat for separate periods. Or enter csv.',
'sources':'Enter source names separated by spaces from pv wind biogas diesel grid',
'weather':'Enter nasa for NASA POWER or csv for uploads.',
'feed':'Biogas feedstock kg/day | yield m3/kg | gas heating value kWh/m3',
'finance':'Project life years | nominal discount % | inflation %',
'limits':'Maximum unmet load % | minimum renewable share % of served energy',
'cases':'Sensitivity multipliers per line. Load | all fuel and grid prices | solar. Enter default for +10% load, +20% prices and -10% sun separately.'}
for key in KINDS:
    PROMPTS[key] = (key.upper()+' library. One model per line. Per-unit ratings in kW unless specified. Include count 0 to allow omission.\n'+BASE+EXTRA.get(key,''))


def check(value,msg='Check fields, ranges and separators.'):
    if not value:
        raise ValueError(msg)


def num(s,lo=0,hi=1e12):
    x = float(s)
    check(lo<=x<=hi, f'Expected {lo:g} to {hi:g}.')
    return x


def integer(s,lo=1,hi=100000):
    x = num(s,lo,hi)
    check(x.is_integer(),'Expected a whole number.')
    return int(x)


def label(s):
    check(0<len(s)<=50 and s.isprintable())
    return s


def parse(k,s):
    s = s.strip()
    lines = [[x.strip() for x in line.split('|')] for line in s.splitlines()]
    check(lines)
    if k=='battery' and s.lower()=='off':
        return []
    if k in ('site','finance','limits','feed'):
        check(len(lines)==1,'Send one line for this section.')
    if k=='name':
        return label(s)
    if k=='site':
        name,a,b,y = lines[0]
        return label(name),num(a,-90,90),num(b,-180,180),integer(y,1981,datetime.now().year-1)
    if k=='sources':
        keys = s.lower().split()
        check(set(keys)<=set(SOURCES))
        return list(dict.fromkeys(keys))
    if k=='weather':
        check(s.lower() in ('csv','nasa'))
        return s.lower()
    if k=='load':
        if s.lower()=='csv':
            return 'csv'
        return [(label(n),num(w,.000001),integer(q),integer(h,0,23),num(t,.000001,24))
                for n,w,q,h,t in lines]
    if k=='finance':
        y,d,i = lines[0]
        return integer(y,1,100),num(d,0,100),num(i,0,100)
    if k=='limits':
        a,b = lines[0]
        return num(a,0,100),num(b,0,100)
    if k=='feed':
        a,b,c = lines[0]
        return num(a),num(b),num(c,.000001)
    if k=='cases':
        if s.lower()=='default':
            return [(1.1,1,1),(1,1.2,1),(1,1,.9)]
        return [(num(a,.001,100),num(b,0,100),num(c,0,100)) for a,b,c in lines]
    models = []
    for row in lines:
        name,size,counts,cap,rep,om,life,eff,*rest = row
        check(all(x['name']!=name for x in models),'Use unique model names.')
        m = dict(name=label(name),unit=num(size,.000001),
                 counts=sorted(set(integer(x,0) for x in counts.split(','))),
                 cap=num(cap),rep=num(rep),om=num(om),life=integer(life),eff=num(eff,.001,100)/100)
        if k=='pv':
            c,r = rest
            m.update(coef=num(c,-10,10),rise=num(r))
        elif k=='wind':
            curve, = rest
            pairs = [(num(x),num(y,0,m['unit'])) for x,y in
                     (pair.split(':') for pair in curve.split(','))]
            check(len(pairs)>=2 and all(a[0]<b[0] for a,b in zip(pairs,pairs[1:])))
            m.update(curve=pairs)
        elif k=='battery':
            r, = rest
            m.update(rate=num(r,.000001))
        elif k in ('biogas','diesel','grid'):
            check(len(rest)==2+(k=='diesel'))
            m.update(price=num(rest[0]),carbon=num(rest[1]))
            if k=='diesel':
                m.update(lhv=num(rest[2],.000001))
        else:
            check(not rest)
        models.append(m)
    return models


def hours(year):
    start = datetime(year,1,1)
    return [start+timedelta(hours=h) for h in range((datetime(year+1,1,1)-start).days*24)]


def template(year):
    return ('timestamp,'+','.join(HEAD.values())+'\n'+
            ''.join(f'{h:%Y-%m-%d %H:00},,,,\n' for h in hours(year))).encode()


def series(k,values):
    a = np.asarray(values,dtype=float)
    check(np.isfinite(a).all() and (a >= (-100 if k=='temp' else 0)).all()
          and a.max()<=dict(solar=2000,wind=150,temp=100,load=1e12)[k],
          f'Invalid or missing {HEAD[k]}. Check units.')
    check(k!='load' or a.sum()>0,'Load must have positive annual energy.')
    return a


def upload(raw,year):
    rows = csv.reader(io.StringIO(raw.decode('utf-8-sig')),strict=True)
    header = next(rows,[])
    check(len(header)>1 and header[0]=='timestamp' and len(set(header))==len(header)
          and set(header[1:])<=set(HEAD.values()),'Use exact template headers and units.')
    dates = hours(year)
    values = []
    for i,row in enumerate(rows):
        check(i<len(dates) and len(row)==len(header) and row[0]==dates[i].strftime('%Y-%m-%d %H:00')
              and all(v.strip() for v in row),f'Check date, columns or missing value at line {i+2}.')
        values.append(row[1:])
    check(len(values)==len(dates),f'Expected {len(dates)} consecutive hours.')
    return {k:series(k,[row[header.index(h)-1] for row in values]) for k,h in HEAD.items() if h in header}


def appliances(items,year):
    day = np.zeros(24)
    for _,w,q,start,duration in items:
        for i in range(math.ceil(duration)):
            day[(start+i)%24] += w*q*min(1,duration-i)/1000
    return np.tile(day,len(hours(year))//24)


def nasa(site):
    _,lat,lon,y = site
    keys = {'solar':'ALLSKY_SFC_SW_DWN','wind':'WS10M','temp':'T2M'}
    res = requests.get('https://power.larc.nasa.gov/api/temporal/hourly/point',
        params=dict(parameters=','.join(keys.values()),community='RE',latitude=lat,
                    longitude=lon,start=f'{y}0101',end=f'{y}1231',format='JSON',
                    **{'time-standard':'LST'}),timeout=90)
    res.raise_for_status()
    obj = res.json()
    result = {}
    for k,key in keys.items():
        unit = obj['parameters'][key]['units'].lower().replace(' ','').replace('^','').replace('²','2')
        valid = dict(solar=['wh/m2','kw-hr/m2','kwhr/m2','kwh/m2','w/m2','w-hr/m2'],
                     temp=['c','°c','degc'],wind=['m/s'])
        check(unit in valid[k],f'Unexpected NASA unit {unit}')
        vals = obj['properties']['parameter'][key]
        check(len(vals)==len(hours(y)),'NASA date coverage incomplete.')
        result[k] = series(k,[float(vals[h.strftime('%Y%m%d%H')])*(1000 if unit.startswith('kw') else 1)
                              for h in hours(y)])
    return result
