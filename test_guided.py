import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock,patch
from telegram import Location
import bot
from inputs import parse
from wizard import BACK,USE,ADD,DONE,MANUAL,DEFAULT,NEXT,CANCEL,POINT,CURVE,answer


class Guided(IsolatedAsyncioTestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name)
        self.msg=SimpleNamespace(chat_id=42,reply_text=AsyncMock(),photo=None,document=None)

    def read(self):
        return json.loads((self.folder/'project.json').read_text('utf8'))

    async def send(self,*replies):
        for value in replies:
            self.msg.text=value if isinstance(value,str) else None
            self.msg.location=value if isinstance(value,Location) else None
            await bot.handle(SimpleNamespace(effective_message=self.msg),None,workspace=self.folder)
        return self.msg.reply_text.await_args.args[0]

    async def test_full(self):
        self.assertIn('Where',await self.send('/start','House'))
        await self.send(MANUAL,'My town','6.5')
        self.assertIn('Longitude',await self.send('190'))
        await self.send('3.4',USE,'2025','Fan','50','2','18','4',ADD,'Lamp','10','1','20','2',DONE)
        await self.send('Solar PV','Grid','✓ Grid',NEXT,'NASA POWER')
        await self.send('Panel','0.5','1,2','10','8','1','20','98','-0.4','25',DONE)
        await self.send('No battery')
        for model in ['Controller A','Inverter A']:
            await self.send(model,'1','1','10','8','1','10','95',DONE)
        self.assertIn('Ready',await self.send('20','10','4','5','80',DEFAULT))
        p={k:parse(k,v) for k,v in self.read()['raw'].items()}
        self.assertEqual(p['sources'],['pv'])
        self.assertEqual(len(p['load']),2)
        self.assertNotIn('|',await self.send('Review'))
        await self.send('Edit','Finances','30',CANCEL)
        self.assertEqual(self.read()['raw']['finance'],'20|10|4')

    async def test_search(self):
        (self.folder/'project.json').write_text(json.dumps(dict(raw=dict(name='Existing'),field='site',files={})))
        with patch('wizard.lookup',return_value=[['Lagos, Nigeria','6.45','3.39']]):
            await self.send('Lagos, Nigeria')
            self.assertIn('6.45',await self.send('1. Lagos, Nigeria'))
            self.assertIn('completed',await self.send(USE,'/start'))
            await self.send('2024')
        self.assertEqual(self.read()['raw']['site'],'Lagos, Nigeria|6.45|3.39|2024')

    async def test_pin(self):
        await self.send('/start','Test',Location(longitude=0,latitude=0),USE,BACK,USE,'2024')
        self.assertEqual(parse('site',self.read()['raw']['site'])[1:3],(0,0))

    async def test_wind(self):
        d={}
        for s in ['Turbine','3','0,1','1','1','1','15','99','1','0',POINT,'7','3',CURVE,DONE]:
            value=await answer('wind',d,s)
        self.assertEqual(parse('wind',value)[0]['curve'],[(1,0),(7,3)])
