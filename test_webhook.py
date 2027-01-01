import unittest
from types import SimpleNamespace
from unittest.mock import patch,AsyncMock
from starlette.testclient import TestClient
from api import index


class Store:
    def __init__(self):
        self.data={}

    async def query_blobs(self,prefix):
        for path in self.data:
            if path.startswith(prefix):
                yield SimpleNamespace(pathname=path)

    async def get_blob(self,path,access):
        assert access=='private'
        return SimpleNamespace(body=self.data[path])

    async def put_blob(self,path,data,access):
        assert access=='private'
        self.data[path]=data

    async def delete_blob(self,path):
        del self.data[path]


class Webhook(unittest.TestCase):
    def test_session(self):
        store=Store()
        with patch.object(index,'TOKEN','dummy'),patch.object(index,'SECRET','test'),patch.object(index,'blob',store),patch.object(index,'Bot') as bot,patch.object(index,'Update') as updates,TestClient(index.app) as client:
            bot.return_value=AsyncMock()
            msg=SimpleNamespace(text='/start',photo=None,document=None,chat_id=42,reply_text=AsyncMock())
            updates.de_json.side_effect=lambda payload,bot: SimpleNamespace(effective_message=msg,update_id=payload['update_id'])
            self.assertEqual(client.get('/api/index').status_code,200)
            self.assertEqual(client.post('/api/index',json={}).status_code,403)
            def send(i):
                r=client.post('/api/index',headers={'X-Telegram-Bot-Api-Secret-Token':'test'},
                    json={'update_id':i,'message':{'chat':{'id':42,'type':'private'}}})
                self.assertEqual(r.status_code,200)
            send(1)
            msg.text='Example'
            send(2)
            self.assertIn('Location',msg.reply_text.await_args.args[0])
            send(2)
            self.assertEqual(msg.reply_text.await_count,3)
            self.assertEqual(len(store.data),1)
