"""All values are synthetic arithmetic fixtures, never project defaults."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from openpyxl import load_workbook
from inputs import parse,upload,template,appliances,hours,nasa
from engine import run,evaluate,options
from reports import export
from bot import steps,missing
from unittest.mock import AsyncMock,Mock
import bot

RAW = dict(name='SYNTHETIC TEST ONLY',site='Test | 0 | 0 | 2024',
           load='Lamp|1000|2|23|1.5',sources='pv wind grid diesel biogas',weather='csv',
           pv='Panel|2|1,2|100|50|1|2|100|0|0',
           wind='Rotor|1|0,1|100|50|1|2|100|0:0,5:1,10:0',
           battery='Pack|3|0,1|100|50|1|2|100|2',
           inverter='AC|2|1|100|50|1|2|100',controller='DC|4|1|100|50|1|2|100',
           grid='Line|1|1|100|50|1|2|100|1|0.5',
           diesel='Engine|1|1|100|50|1|2|50|2|3|10',
           biogas='Digester|1|1|100|50|1|2|50|1|0',feed='1|0.1|10',
           finance='3|0|0',limits='10|0',cases='default')


def example(folder):
    p={k:parse(k,s) for k,s in RAW.items()}
    n=len(hours(2024))
    data=dict(load=appliances(p['load'],2024),solar=np.tile([0]*8+[500]*8+[0]*8,n//24),
              wind=np.full(n,2.5),temp=np.full(n,25))
    results=run(p,data)
    return export(p,data,results,folder,folder)


class Project(unittest.TestCase):
    def setUp(self):
        self.p={k:parse(k,s) for k,s in RAW.items()}

    def test_supply(self):
        p=self.p
        self.assertEqual(set(steps(p)),set(p))
        self.assertEqual(len(list(options(p))),8)
        self.assertEqual(len(missing(p,{})),3)
        d={k:p[k][0]|dict(n=1,size=1) for k in ['biogas','grid','diesel']}
        # 48 kWh. Gas .5, grid 24, diesel 23.5 at 5 kWh/L.
        v,c,h=evaluate(p,dict(load=np.full(24,2.)),d,(1,1,1))
        self.assertAlmostEqual(v[5],4.7)
        self.assertAlmostEqual(v[6],.1)
        self.assertAlmostEqual(v[7],26.1)
        self.assertAlmostEqual(v[0],300+150+3*(3+.1+24+9.4))
        self.assertAlmostEqual(v[1],v[0]/144)
        self.assertAlmostEqual(v[2],100*.5/48)
        self.assertEqual(h[:,9].sum(),0)

    def test_reject(self):
        p={k:self.p[k] for k in ['grid','finance','cases','limits']}
        r=run(p,dict(load=np.full(24,2.)))
        self.assertFalse(r[0][1][0][0])
        self.assertEqual(r[0][1][0][2][3],50)

    def test_csv(self):
        raw=template(2024).replace(b'solar_W_m2,wind_m_s,temperature_C,',b'').replace(b',,,,',b',1')
        self.assertEqual(len(upload(raw,2024)['load']),8784)
        for bad in [raw.replace(b'kW',b'W'),raw[:-4],raw.replace(b',1',b',nan',1),
                    raw.replace(b'01:00',b'00:00',1)]:
            with self.assertRaises(ValueError):
                upload(bad,2024)
        np.testing.assert_equal(appliances(self.p['load'],2024)[[23,0,1]],[2,1,0])

    @patch('inputs.requests.get')
    def test_nasa(self,get):
        units=dict(ALLSKY_SFC_SW_DWN='kWh/m^2',WS10M='m/s',T2M='C')
        vals={h.strftime('%Y%m%d%H'):.5 for h in hours(2024)}
        get.return_value.json.return_value=dict(parameters={k:dict(units=u) for k,u in units.items()},
            properties=dict(parameter={k:vals for k in units}))
        self.assertEqual(nasa(self.p['site'])['solar'][0],500)

    def test_export(self):
        with tempfile.TemporaryDirectory() as folder:
            pdf,xlsx=example(Path(folder))
            self.assertTrue(pdf.read_bytes().startswith(b'%PDF'))
            book=load_workbook(xlsx,read_only=True)
            self.assertEqual(book['Hourly'].max_row,8785)
            self.assertEqual(book.worksheets[0].max_row,33)
            book.close()


class Wizard(unittest.IsolatedAsyncioTestCase):
    async def test_wizard(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(bot,'ROOT',Path(folder)):
            msg=Mock(chat_id=1,document=None,photo=None,reply_text=AsyncMock())
            update=Mock(effective_message=msg)
            async def send(s):
                msg.text=s
                await bot.handle(update,None)
                return msg.reply_text.await_args.args[0]
            await send('/start')
            p={k:parse(k,s) for k,s in RAW.items()}
            for k in steps(p):
                reply=await send(RAW[k])
            self.assertIn('Upload CSV',reply)
            await send('/edit')
            await send('weather')
            self.assertIn('Ready',await send('nasa'))
            self.assertIn('nasa',await send('/review'))

    def test_no_solution_export(self):
        p={k:parse(k,RAW[k]) for k in ('site','name','grid','finance','cases','limits')}
        data=dict(load=np.full(8784,2.))
        with tempfile.TemporaryDirectory() as folder:
            pdf,xls=export(p,data,run(p,data),Path(folder),Path(folder))
            self.assertTrue(xls.exists() and pdf.exists())
