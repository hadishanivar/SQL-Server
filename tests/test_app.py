import unittest
from unittest.mock import patch

import app as webapp


class FakeCursor:
    def __init__(self, first=None, many=None): self.first, self.many, self.rowcount = first, many or [], 1; self.calls=[]
    def execute(self, *args): self.calls.append(args); return self
    def fetchone(self): return self.first
    def fetchall(self): return self.many


class FakeConnection:
    def __init__(self, cursors): self.cursors=list(cursors); self.committed=False
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def cursor(self): return self.cursors.pop(0)
    def commit(self): self.committed=True


class AppTests(unittest.TestCase):
    def setUp(self):
        webapp.app.config['TESTING'] = True
        self.client = webapp.app.test_client()
        webapp._connection = None
        webapp._activity.clear()

    def test_home_loads(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('دیتابیس‌نگار'.encode(), response.data)

    def test_quote_identifier_escapes_closing_bracket(self):
        self.assertEqual(webapp.quote_identifier('odd]name'), '[odd]]name]')

    def test_connection_string_sql_auth_and_instance(self):
        value = webapp.connection_string({'server':'LOCAL','instance':'SQLEXPRESS','auth':'sql','username':'user','password':'p}ass','driver':'ODBC Driver 18 for SQL Server'})
        self.assertIn('SERVER={LOCAL\\SQLEXPRESS}', value)
        self.assertIn('UID={user}', value)
        self.assertIn('PWD={p}}ass}', value)
        legacy = webapp.connection_string({'server':'localhost','auth':'sql','username':'u','password':'p','encrypt':False})
        self.assertIn('Encrypt=no', legacy)

    def test_connect_requires_server(self):
        response = self.client.post('/api/connect', json={})
        self.assertEqual(response.status_code, 400)

    def test_connect_success_with_mocked_driver(self):
        connection = FakeConnection([FakeCursor(('DEV-SQL', '16.0')), FakeCursor(many=[('AppDB',), ('master',)])])
        with patch.object(webapp, 'get_connection', return_value=connection):
            response = self.client.post('/api/connect', json={'server':'localhost','auth':'sql','username':'reader','password':'secret'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['serverName'], 'DEV-SQL')
        self.assertEqual(response.json['databases'], ['AppDB', 'master'])
        self.assertNotIn('secret', response.get_data(as_text=True))

    def test_failed_connection_is_reported_without_crashing(self):
        with patch.object(webapp, 'get_connection', side_effect=RuntimeError('driver unavailable')):
            response = self.client.post('/api/connect', json={'server':'localhost','auth':'sql','username':'reader','password':'secret'})
        self.assertEqual(response.status_code, 503)
        self.assertIn('driver unavailable', response.json['error'])

    def test_update_refuses_table_without_primary_key(self):
        response = self.client.post('/api/update', json={'database':'AppDB','schema':'dbo','table':'Items','field':'Title','value':'x','description':'fix'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('کلید اصلی', response.json['error'])

    def test_update_commits_one_keyed_value_and_logs_reason(self):
        cursor = FakeCursor(first=('before',))
        conn = FakeConnection([cursor])
        metadata = [{'name':'id','type':'int','identity':True,'computed':False,'primaryKey':True},
                    {'name':'title','type':'nvarchar','identity':False,'computed':False,'primaryKey':False}]
        with patch.object(webapp, 'get_connection', return_value=conn), patch.object(webapp, 'get_table_metadata', return_value=metadata):
            response = self.client.post('/api/update', json={'database':'AppDB','schema':'dbo','table':'Items','field':'title','key':{'id':7},'value':'after','description':'اصلاح عنوان'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(conn.committed)
        self.assertEqual(response.json['oldValue'], 'before')
        self.assertEqual(cursor.calls[-1][1], ('after', 7))
        self.assertEqual(webapp._activity[-1]['description'], 'اصلاح عنوان')

    def test_report_download_is_markdown(self):
        response = self.client.get('/api/report.md')
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/markdown', response.content_type)
        self.assertIn('# گزارش تغییرات'.encode(), response.data)


if __name__ == '__main__': unittest.main()
