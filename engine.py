"""One-hour steps. Power in kW, energy in kWh."""
import numpy as np


def solar(ghi, temp, kw, coefficient, rise, efficiency, limit):
    cell = temp + rise * ghi / 1000
    return np.minimum(limit, kw * ghi / 1000 *
                      np.maximum(0, 1 + coefficient * (cell - 25) / 100)) * efficiency


def storage(load, generation, capacity, rate, roundtrip, inverter, efficiency):
    """DC renewables and usable battery share an inverter. Start empty."""
    eta = roundtrip ** .5
    soc = 0.
    rows = []
    for demand, power in zip(load, generation, strict=True):
        target = min(demand, inverter) / efficiency
        discharge = min(max(target - power, 0), rate, soc * eta)
        charge = min(max(power - target, 0), rate, (capacity - soc) / eta)
        soc = min(capacity, max(0., soc + charge * eta - discharge / eta))
        served = min(target, power + discharge) * efficiency
        rows.append((served, max(0., power - target - charge), soc))
    return np.array(rows).T

from itertools import product
from math import prod

KINDS = 'pv wind battery controller inverter biogas diesel grid'.split()
SOURCES = 'pv wind biogas diesel grid'.split()
COLUMNS = ['Load kWh', 'PV DC kWh', 'Wind DC kWh', 'Inverter AC kWh',
           'Excess DC kWh', 'SOC kWh', 'Biogas AC kWh', 'Diesel AC kWh',
           'Grid AC kWh', 'Unmet kWh']
METRICS = ['NPC NGN', 'COE NGN/kWh', 'Renewable %', 'Unmet %', 'Excess DC kWh',
           'Diesel L', 'Biogas m3', 'CO2e kg', 'Served kWh', 'Capital NGN',
           'O&M NGN/y', 'Energy NGN/y']


def options(p):
    groups = []
    for k in KINDS:
        choices = []
        for m in p.get(k, []):
            for n in m['counts']:
                if n:
                    choices.append(dict(m, n=n, size=n*m['unit']))
                elif None not in choices:
                    choices.append(None)
        groups.append(choices or [None])
    if prod(map(len, groups)) * (1 + len(p['cases'])) > 10000:
        raise ValueError('Reduce counts or cases to at most 10,000 trials.')
    for items in product(*groups):
        d = {k:m for k,m in zip(KINDS, items) if m}
        dc = 'pv' in d or 'wind' in d
        if not any(k in d for k in SOURCES):
            continue
        if dc != ('controller' in d) or dc != ('inverter' in d):
            continue
        if dc or 'battery' not in d:
            yield d


def evaluate(p, data, d, case):
    load_factor, price_factor, sun_factor = case
    load = data['load'] * load_factor
    zero = np.zeros_like(load)
    pv = wind = ac = waste = soc = zero
    if 'inverter' in d:
        inv, ctl = d['inverter'], d['controller']
        if 'pv' in d:
            m = d['pv']
            pv = solar(data['solar'] * sun_factor, data['temp'], m['size'],
                       m['coef'], m['rise'], m['eff'], np.inf)
        if 'wind' in d:
            m = d['wind']
            x,y = zip(*m['curve'])
            wind = m['n'] * m['eff'] * np.interp(data['wind'], x,y,left=0,right=0)
        dc = np.minimum(pv + wind, ctl['size'])
        b = d.get('battery', {})
        ac,waste,soc = storage(load.tolist(), (dc * ctl['eff']).tolist(),
                               b.get('size',0), b.get('rate',0)*b.get('n',0),
                               b.get('eff',1), inv['size'], inv['eff'])
        waste = waste + np.maximum(0,pv+wind-dc)
    left = np.maximum(0, load-ac)
    output = []
    bill = emissions = 0.
    fuel = {}
    for k in ['biogas','grid','diesel']:
        r = zero
        if k in d:
            m = d[k]
            r = np.minimum(left, m['size'])
            energy = m['eff'] * m.get('lhv',1)
            if k == 'biogas':
                kg, yield_, heating = p['feed']
                energy *= heating
                daily = r.reshape(-1,24)
                before = daily.cumsum(axis=1) - daily
                r = np.minimum(daily, np.maximum(0, kg*yield_*energy-before)).ravel()
            left = np.maximum(0,left-r)
            fuel[k] = r.sum()/energy
            bill += fuel[k]*m['price']*price_factor
            emissions += fuel[k]*m['carbon']
        output.append(r)
    bio,grid,diesel = output
    served = load.sum()-left.sum()
    unmet = 100*left.sum()/load.sum()
    share = min(100.,100*(ac.sum()+bio.sum())/served) if served>0 else 0.
    years,discount,inflation = p['finance']
    capital,om = [sum(m[key]*m['n'] for m in d.values()) for key in ('cap','om')]
    t = np.arange(1, int(years)+1)
    factors = ((1+inflation/100)/(1+discount/100))**t
    replacements = sum(m['rep']*m['n']*((t%m['life']==0)&(t<years)) for m in d.values())
    cash = np.r_[capital, (replacements+om+bill)*factors]
    metrics = [cash.sum(), cash.sum()/(served*factors.sum()) if served else None,
               share,unmet,waste.sum(),fuel.get('diesel',0),fuel.get('biogas',0),
               emissions,served,capital,om,bill]
    hourly = np.column_stack([load,pv,wind,ac,waste,soc,bio,diesel,grid,left])
    return metrics,cash,hourly


def run(p,data,progress=lambda *_:None):
    configs = list(options(p))
    if not configs:
        raise ValueError('No compatible systems. Include positive source counts and matching DC equipment.')
    cases = [(1,1,1)] + p['cases']
    results = []
    total = len(configs)*len(cases)
    for j,case in enumerate(cases):
        rows = []
        for i,d in enumerate(configs):
            v,_,_ = evaluate(p,data,d,case)
            ok = v[8]>0 and v[3]<=p['limits'][0]+1e-9 and v[2]>=p['limits'][1]-1e-9
            rows.append((bool(ok),d,v))
            progress(j*len(configs)+i+1,total)
        results.append((case, sorted(rows,key=lambda a:(not a[0],a[2][0]))))
    return results


def describe(d):
    return ' + '.join(f"{k} {m['name']} x{m['n']}" for k,m in d.items())

