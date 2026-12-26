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

    def test_update_replaces_previous_display_value_for_same_cell(self):
        metadata = [
            {'name': 'id', 'type': 'int', 'identity': True, 'computed': False, 'primaryKey': True},
            {'name': 'title', 'type': 'nvarchar', 'identity': False, 'computed': False, 'primaryKey': False},
        ]

        def save(old, new):
            connection = FakeConnection([FakeCursor(first=(old,))])
            with patch.object(webapp, 'get_connection', return_value=connection), patch.object(webapp, 'get_table_metadata', return_value=metadata):
                response = self.client.post('/api/update', json={
                    'database': 'AppDB', 'schema': 'dbo', 'table': 'Items', 'field': 'title',
                    'key': {'id': 7}, 'value': new, 'description': 'اصلاح عنوان',
                })
            self.assertEqual(response.status_code, 200)

        save('before', 'after')
        save('after', 'latest')
        self.assertEqual(len(webapp.activity_items()), 1)
        self.assertEqual(webapp.activity_items()[0]['old'], 'after')
        self.assertEqual(webapp.activity_items()[0]['new'], 'latest')

    def test_activity_keeps_only_latest_value_per_record_and_field(self):
        base = {
            'time': '2026-12-26T10:00:00+00:00', 'database': 'AppDB',
            'schema': 'dbo', 'table': 'Items', 'key': "{'id': 7}",
            'keyDisplay': 'id=7', 'description': 'اصلاح',
        }
        webapp.record_activity({**base, 'field': 'title', 'old': 'before', 'new': 'after', 'keyValue': {'id': 7}})
        webapp.record_activity({**base, 'field': 'title', 'old': 'after', 'new': 'latest', 'keyValue': {'id': 7}})
        webapp.record_activity({**base, 'field': 'title', 'old': 'other', 'new': 'other-new', 'keyValue': {'id': 8}})
        webapp.record_activity({**base, 'field': 'amount', 'old': 1, 'new': 2, 'keyValue': {'id': 7}})

        items = webapp.activity_items('AppDB', 'dbo', 'Items')
        self.assertEqual(len(items), 3)
        title_for_7 = [item for item in items if item['field'] == 'title' and item['keyValue'] == {'id': 7}]
        self.assertEqual(len(title_for_7), 1)
        self.assertEqual(title_for_7[0]['new'], 'latest')
        response = self.client.get('/api/activity?database=AppDB&schema=dbo&table=Items')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['count'], 3)
        self.assertNotIn('keyValue', response.json['activities'][0])

    def test_changed_only_rows_include_pk_and_changed_columns_only(self):
        metadata = [
            {'name': 'id', 'type': 'int', 'identity': True, 'computed': False, 'primaryKey': True},
            {'name': 'title', 'type': 'nvarchar', 'identity': False, 'computed': False, 'primaryKey': False},
            {'name': 'unchanged', 'type': 'nvarchar', 'identity': False, 'computed': False, 'primaryKey': False},
        ]
        webapp.record_activity({
            'database': 'AppDB', 'schema': 'dbo', 'table': 'Items', 'field': 'title',
            'key': "{'id': 7}", 'keyValue': {'id': 7}, 'old': 'before', 'new': 'after',
        })
        count_cursor = FakeCursor(first=(1,))
        data_cursor = FakeCursor(many=[(7, 'after')])
        connection = FakeConnection([count_cursor, data_cursor])
        with patch.object(webapp, 'get_connection', return_value=connection), patch.object(webapp, 'get_table_metadata', return_value=metadata):
            response = self.client.get('/api/rows?database=AppDB&schema=dbo&table=Items&changedOnly=true')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([column['name'] for column in response.json['columns']], ['id', 'title'])
        self.assertEqual(response.json['rows'][0]['title'], 'after')
        self.assertEqual(response.json['rows'][0]['__key'], {'id': 7})
        self.assertNotIn('[unchanged]', data_cursor.calls[0][0])
        self.assertIn('[id]=?', data_cursor.calls[0][0])

    def test_clear_activity_never_opens_database_connection(self):
        webapp.record_activity({
            'database': 'AppDB', 'schema': 'dbo', 'table': 'Items', 'field': 'title',
            'key': "{'id': 7}", 'keyValue': {'id': 7}, 'old': 'before', 'new': 'after',
        })
        with patch.object(webapp, 'get_connection', side_effect=AssertionError('database must not be touched')):
            response = self.client.post('/api/activity/clear')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['cleared'])
        self.assertFalse(response.json['databaseChanged'])
        self.assertEqual(webapp.activity_items(), [])
        report = self.client.get('/api/report.md').get_data(as_text=True)
        self.assertNotIn('after', report)

    def test_report_download_is_markdown(self):
        response = self.client.get('/api/report.md')
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/markdown', response.content_type)
        self.assertIn('# گزارش تغییرات'.encode(), response.data)


if __name__ == '__main__': unittest.main()
