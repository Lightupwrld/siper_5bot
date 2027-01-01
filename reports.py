import json
import textwrap
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
from matplotlib.ticker import MaxNLocator
from engine import evaluate,describe,COLUMNS,METRICS,KINDS
from inputs import hours,HEAD

NAVY = '#14334b'
TEAL = '#008477'
GOLD = '#df8624'


def symbol(ax,k):
    """Original line drawings for equipment without a user photo."""
    from matplotlib.patches import Rectangle, Circle
    ax.set(xlim=(0,10),ylim=(0,10),aspect='equal')
    def box(x,y,w,h):
        ax.add_patch(Rectangle((x,y),w,h,ec=NAVY,fc='#e8f4f2',lw=1.6))
    def line(x,y):
        ax.plot(x,y,color=TEAL,lw=1.6)
    if k=='pv':
        box(1,3,8,5)
        for x in (3,5,7):
            line([x,x],[3,8])
        line([1,9],[5.5,5.5])
        line([5,5],[3,1])
        line([3,7],[1,1])
    elif k=='wind':
        line([5,5],[1,6])
        for a in np.arange(3)*2*np.pi/3:
            line([5,5+3.5*np.sin(a)],[6,6+3.5*np.cos(a)])
        ax.add_patch(Circle((5,6),.55,color=NAVY))
    elif k=='grid':
        line([2,5,8],[1,9,1])
        for y in (4,6,8):
            line([1,9],[y,y])
        line([2,6,4,8],[1,6,6,1])
    elif k=='battery':
        box(2,7,1,1)
        box(7,7,1,1)
        box(1,2,8,5)
        line([2,4],[5,5])
        line([3,3],[4,6])
        line([6,8],[5,5])
    elif k in ('diesel','biogas'):
        box(6,6,1,2)
        box(1,2,8,5)
        ax.add_patch(Circle((3.3,4.5),1.4,ec=TEAL,fill=False,lw=2))
        for y in (3,4,5,6):
            line([6,8],[y,y])
    else:
        box(1,1,8,8)
        line([2,8],[2,8])
        line([2,4],[7,7])
        x=np.linspace(5,8,50)
        line(x,3+.6*np.sin(2*x) if k=='inverter' else np.full_like(x,3))
NOTES = """Preliminary estimates only. Confirm site measurements, equipment compatibility, surge ratings, fuel supply and supplier quotes before procurement.
Hourly local solar time. Constant one-year profile repeated without degradation. Appliance energy (kWh) = W x quantity x hours / 1000. Fractional final hours are averaged. Input CSV replaces appliances.
NASA POWER (if selected): hourly GHI, 10 m wind and 2 m temperature. No tilt or hub-height correction. Uploaded weather uses the same conventions. Missing series are not estimated.
PV DC kW = rated kW x GHI / 1000 W/m2 x max(0, 1 + coef x (Tcell - 25 C)/100) x efficiency. Tcell = air C + rise x GHI / 1000. Wind DC kW = interpolated curve x count x efficiency, zero beyond endpoints.
DC generation is clipped at controller rating then multiplied by efficiency. Inverter output limited by AC rating. Battery starts empty. SOC change (kWh) = charge x sqrt(roundtrip) - discharge / sqrt(roundtrip), at one-hour steps. Final SOC receives no credit.
Serve demand from DC via inverter, then battery via inverter, biogas, grid and diesel. Surplus DC charges storage. Excess includes controller clipping and unused DC. No exports or AC charging. Grid always available up to rating.
Fuel L or m3 = AC kWh / (efficiency x heating value). Biogas m3/day = kg/day x m3/kg. Daily allowance expires at midnight. Grid purchases = delivered kWh / efficiency. CO2e kg = sum of each purchase x supplied factor. Operational emissions only.
Unmet % = 100 x unserved / load. Renewable % = 100 x (inverter AC + biogas AC) / served. Annual energy in kWh. Constant efficiency, no startup, minimum runtime or part-load corrections.
Real discount r = (1 + nominal)/(1 + inflation) - 1. NPC (NGN) = capital + sum of (O&M + purchases + replacements)/(1+r)^year. End-year replacements at lifetime multiples before project end. No salvage, subsidies or tax.
COE (NGN/kWh) = NPC / sum of annual served kWh discounted at r. Sensitivities multiply load, all purchase prices and GHI independently as specified. Each case is re-optimised.
Library units: unit and size in kW except usable battery kWh. Eff is fractional. Costs NGN per unit, om per year. Life years. Rate kW, curve m/s and kW, coef %/C, rise C. Price NGN and carbon kg CO2e per L, m3 or purchased kWh. LHV kWh/L.
Site = place, latitude and longitude degrees, year. Load = name, W, count, start hour, duration h. Feed = kg/day, m3/kg, kWh/m3. Finance = years, nominal %, inflation %. Limits = maximum unmet %, minimum renewable %."""


def sheets(path,p,data,results,hourly,cash,dates):
    wb = Workbook()
    wb.remove(wb.active)
    def sheet(name,cols,rows):
        ws = wb.create_sheet(name)
        ws.append(cols)
        for n,row in enumerate(rows,2):
            ws.append(list(row))
            for i in range(1,len(cols)+1):
                cell = ws.cell(n,i)
                if cell.data_type=='f':
                    cell.data_type = 's'
                if cell.data_type=='n':
                    cell.number_format='#,##0.0000'
        ws.freeze_panes='B2'
        ws.auto_filter.ref=ws.dimensions
        for i,c in enumerate(ws[1],1):
            c.font=Font(bold=True,color='FFFFFF')
            c.fill=PatternFill('solid',fgColor='14334B')
            ws.column_dimensions[get_column_letter(i)].width=65 if c.value in ('Design','Details') else 22
    sheet('Preliminary results',['Case','Load factor','Price factor','Sun factor','Feasible','Design']+METRICS,
          ([j,*case,ok,describe(d),*v] for j,(case,rows) in enumerate(results) for ok,d,v in rows))
    sheet('Inputs',['Input','Details'],([k,json.dumps(v,ensure_ascii=False)] for k,v in p.items()))
    sheet('Methods',['Details'],([line] for line in NOTES.splitlines()))
    keys = [k for k in HEAD if k in data and k!='load']
    sheet('Hourly',['Local solar time']+[HEAD[k] for k in keys]+(COLUMNS if hourly is not None else ['Load kWh']),
          ([h,*[data[k][i] for k in keys],*(hourly[i] if hourly is not None else [data['load'][i]])]
           for i,h in enumerate(dates)))
    if cash is not None:
        sheet('Discounted costs',['Year','Present cost NGN'],enumerate(cash))
    wb.save(path)


def export(p,data,results,out,folder):
    pdf,xls = out/'feasibility.pdf',out/'results.xlsx'
    dates = hours(p['site'][3])
    months = np.array([h.month for h in dates])
    rows = results[0][1]
    feasible = [r for r in rows if r[0]]
    cash = hourly = None
    if feasible:
        _,d,v = feasible[0]
        _,cash,hourly = evaluate(p,data,d,results[0][0])
    sheets(xls,p,data,results,hourly,cash,dates)
    page = 0
    with PdfPages(pdf) as book, plt.rc_context({'font.size':9,'text.color':NAVY,'axes.edgecolor':'#ccd9dd',
            'axes.spines.top':False,'axes.spines.right':False,'text.parse_math':False}):
        def start(title):
            nonlocal page
            page+=1
            f = plt.figure(figsize=(11.7,8.3))
            f.text(.06,.94,'SIPER   /   PRELIMINARY ESTIMATE',color=TEAL,weight='bold')
            f.text(.06,.87,title,size=21,weight='bold')
            f.text(.06,.035,p['name'][:38]+'   /   '+p['site'][0][:32]+'   /   '+str(p['site'][3]))
            f.text(.93,.035,str(page).zfill(2))
            return f
        def finish(f):
            book.savefig(f)
            plt.close(f)
        def table(f,cols,body,y,h):
            ax=f.add_axes([.055,y,.89,h])
            ax.axis('off')
            t=ax.table(cellText=body,colLabels=cols,bbox=[0,0,1,1],cellLoc='center')
            for (r,c),cell in t.get_celld().items():
                cell.set_edgecolor('white')
                cell.set_facecolor(NAVY if not r else ('#e8f4f2' if r%2 else '#f1f5f8'))
                if not r:
                    cell.get_text().set_color('white')
        f=start('Feasibility   /   base case')
        f.text(.06,.79,f"{len(feasible)} of {len(rows)} systems feasible     |     Demand {data['load'].sum():,.1f} kWh/year     |     Hourly peak {data['load'].max():,.2f} kW",size=12)
        if feasible:
            f.text(.06,.715,'Recommended for further study   /   lowest feasible NPC',color=TEAL,size=14,weight='bold')
            f.text(.06,.68,textwrap.fill(describe(d),115),va='top')
            f.text(.06,.52,f'Annual diesel {v[5]:,.2f} L    /    biogas {v[6]:,.2f} m3    /    emissions {v[7]:,.2f} kg CO2e    /    served {v[8]:,.2f} kWh')
            table(f,['Rank','NPC NGN','NGN/kWh','Renewable %','Unmet %','Excess DC kWh/y','CO2e kg/y'],
                  [[i]+[f'{a[j]:,.4g}' for j in (0,1,2,3,4,7)] for i,(_,_,a) in enumerate(feasible[:5],1)],.155,.30)
            f.text(.06,.095,'See equipment schedule for rank details. Verify prices and site measurements before procurement.')
        else:
            f.text(.06,.64,'No feasible design. No equipment purchase recommended.',size=15,color=GOLD)
            f.text(.06,.55,'Review the hourly resource data and expand equipment sizes. See Excel for individual constraint failures.')
        finish(f)
        def pages(title,lines):
            wrapped = [w for line in lines for w in textwrap.wrap(line,125)]
            for i in range(0,len(wrapped),29):
                f=start(title)
                for j,line in enumerate(wrapped[i:i+29]):
                    f.text(.06,.8-j*.025,line,size=9)
                finish(f)
        if feasible:
            lines=[]
            for i,(_,design,a) in enumerate(feasible[:5],1):
                lines.append(f'Rank {i}   /   NPC {a[0]:,.2f} NGN   /   COE {a[1]:,.4f} NGN/kWh   /   Diesel {a[5]:.2f} L/y   /   Gas {a[6]:.2f} m3/y')
                for k,m in design.items():
                    lines.append(f"{k.upper()}  {m['name']}   {m['n']} x {m['unit']:g} = {m['size']:g} {'kWh' if k=='battery' else 'kW'}   |   Capital {m['cap']*m['n']:,.2f} NGN")
            pages('Equipment schedule   /   top designs',lines)
            f=start('Recommended system   /   energy paths')
            ax=f.add_axes([.04,.48,.92,.33],xlim=(0,1),ylim=(0,1))
            ax.axis('off')
            points=dict(pv=(.07,.84),wind=(.07,.45),controller=(.26,.65),battery=(.46,.17),
                        inverter=(.46,.65),biogas=(.66,.85),grid=(.66,.5),diesel=(.66,.15),load=(.92,.5))
            for k in [*d,'load']:
                ax.text(*points[k],k.upper(),ha='center',va='center',color='white',bbox=dict(boxstyle='round,pad=.6',fc=TEAL if k=='load' else NAVY,ec='none'))
            for k in d:
                dest=dict(pv='controller',wind='controller',controller='inverter',battery='inverter').get(k,'load')
                # Route DC and backup supply separately
                ax.annotate('',points[dest],points[k],arrowprops=dict(arrowstyle='->',color=GOLD,shrinkA=30,shrinkB=30,
                    connectionstyle='arc3,rad=-.42' if k=='inverter' else 'arc3'))
            if 'battery' in d:
                ax.annotate('',points['battery'],points['controller'],arrowprops=dict(arrowstyle='->',color=GOLD,shrinkA=36,shrinkB=28))
            for i,k in enumerate(d):
                ax=f.add_axes([.06+i*.11,.18,.098,.2])
                ax.axis('off')
                photo=folder/(k+'.jpg')
                if photo.exists():
                    ax.imshow(plt.imread(photo))
                else:
                    symbol(ax,k)
                ax.set_title(k.upper(),size=8)
            f.text(.06,.1,'Original schematic illustrations or project uploads. Battery, if fitted, charges from controller surplus.')
            finish(f)
        def panels(title):
            f=start(title)
            return f,[f.add_axes([x,y,.37,.265]) for y in (.54,.135) for x in (.11,.59)]
        def monthly(ax,a,unit,mean=False):
            ax.set_xticks(range(1,13),list('JFMAMJJASOND'))
            ax.set_xlabel('Month')
            ax.set_ylabel(unit)
            if a is None:
                ax.text(.5,.5,'No data supplied',transform=ax.transAxes,ha='center')
            else:
                ax.bar(range(1,13),[(np.mean if mean else np.sum)(a[months==i]) for i in range(1,13)],color=TEAL)
        f,axes=panels('Resources and demand')
        for ax,k,u in zip(axes,['solar','wind','temp','load'],['Mean GHI (W/m²)','Mean wind (m/s)','Mean air temperature (°C)','Load (kWh)']):
            monthly(ax,data.get(k),u,k!='load')
        finish(f)
        f,axes=panels('Daily demand and sensitivity')
        axes[0].plot(range(24),data['load'].reshape(-1,24).mean(0),color=TEAL)
        axes[0].set(xlabel='Local solar hour (h)',ylabel='Mean demand (kW)')
        axes[1].plot(np.arange(len(dates)//24)+1,data['load'].reshape(-1,24).sum(1),color=NAVY)
        axes[1].set(xlabel='Day of year',ylabel='Daily load (kWh)')
        for ax,j,u in zip(axes[2:],[0,7],['Best NPC (NGN)','Emissions (kg CO2e/year)']):
            ax.bar(range(len(results)),[r[0][2][j] if r[0][0] else np.nan for _,r in results],color=GOLD)
            ax.set(xlabel='Case number (0 = base)',ylabel=u)
            ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        finish(f)
        pages('Sensitivity   /   load, price, sun factors',
              [f'{i}   /   {case}   /   '+(f'{r[0][2][0]:,.2f} NGN   '+describe(r[0][1]) if r[0][0] else 'Infeasible') for i,(case,r) in enumerate(results)])
        if feasible:
            f,axes=panels('Energy and costs   /   recommended system')
            bottom=np.zeros(12)
            for j,name in [(1,'PV DC'),(2,'Wind DC'),(6,'Gas AC'),(7,'Diesel AC'),(8,'Grid AC')]:
                vals=np.array([hourly[months==i,j].sum() for i in range(1,13)])
                axes[0].bar(range(1,13),vals,bottom=bottom,label=name)
                bottom+=vals
            axes[0].set(xlabel='Month',ylabel='Gross supply (kWh)',xticks=range(1,13))
            axes[0].legend(fontsize=6,ncol=5,loc='lower center',bbox_to_anchor=(.5,1))
            charge=hourly[:,5].reshape(-1,24)
            axes[1].fill_between(range(24),charge.min(0),charge.max(0),color=TEAL,alpha=.18,label='Annual range')
            axes[1].plot(range(24),charge.mean(0),color=TEAL,label='Mean')
            axes[1].legend(fontsize=7)
            axes[1].set(xlabel='Local solar hour (h), end of interval',ylabel='Stored energy (kWh)')
            _,dr,inf=p['finance']
            factor=sum(((100+inf)/(100+dr))**t for t in range(1,len(cash)))
            axes[2].bar(['Capital','O&M','Purchases','Replacements'],[v[9],v[10]*factor,v[11]*factor,max(0,v[0]-v[9]-sum(v[10:])*factor)],color=TEAL)
            axes[2].set_ylabel('Present cost (NGN)')
            axes[3].bar(range(len(cash)),-cash,color=GOLD)
            axes[3].xaxis.set_major_locator(MaxNLocator(integer=True))
            axes[3].set(xlabel='Project year',ylabel='Discounted cash flow (NGN)')
            finish(f)
        pages('Methods and assumptions',NOTES.splitlines())
        pages('Project inputs   /   selected library',[k.upper()+'   '+json.dumps(v,ensure_ascii=False) for k,v in p.items()]+['Available data columns   '+', '.join(data)])
    return pdf,xls
