import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import webapp
from bank import get_question
import progress

class BrowserEditorAPI(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict('os.environ',{'SQL_PRACTICE_PROGRESS':str(Path(self.temp.name)/'history.db')})
        self.env.start()
        self.root=patch.object(webapp,'ROOT',Path(self.temp.name));self.root.start()
        self.server=webapp.PracticeServer(('127.0.0.1',0))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3)
        self.root.stop();self.env.stop();self.temp.cleanup()
    def request(self,path,body=None,headers=None):
        defaults={'Origin':self.base,'X-Practice-Token':self.server.token,'Content-Type':'application/json'}
        request=Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers=defaults if headers is None else headers)
        try:
            with urlopen(request,timeout=12) as response:
                content=response.read().decode()
                return response.status,json.loads(content) if 'application/json' in response.headers.get('Content-Type','') else content
        except HTTPError as error:
            return error.code,json.loads(error.read())
    def test_question_and_html_never_reveal_reference_sql(self):
        status,html=self.request('/')
        self.assertEqual(status,200);self.assertIn('SQL code editor',html);self.assertIn('Run Code',html);self.assertIn('Submit Code',html)
        for qid in (1,31):
            status,q=self.request(f'/api/question?question={qid}')
            self.assertEqual(status,200);self.assertNotIn('sql',q);self.assertNotIn('reference',q)
            self.assertNotIn('REGEXP_REPLACE',q['task'])
            status,response=self.request(f'/api/review?question={qid}');self.assertEqual(status,400)
    def test_masking_schema_sample_and_draft_persistence(self):
        _,schemas=self.request('/api/schema?question=31')
        self.assertEqual(schemas[0]['name'],'masking_cases')
        _,sample=self.request('/api/sample?question=31&table=masking_cases')
        self.assertEqual(sample['columns'],['case_id','input_text']);self.assertEqual(len(sample['rows']),30)
        sql='-- My editable draft\nSELECT 1;\n'
        self.assertEqual(self.request('/api/draft',{'question':31,'sql':sql})[0],200)
        _,q=self.request('/api/question?question=31');self.assertEqual(q['draft'],sql)
    def test_run_query_shows_real_results_and_errors_without_recording_attempt(self):
        status,output=self.request('/api/run',{'question':1,'sql':'SELECT case_id,input_text FROM masking_cases ORDER BY case_id LIMIT 2'})
        self.assertEqual(status,200);self.assertEqual(len(output['rows']),2)
        status,error=self.request('/api/run',{'question':1,'sql':'SELECT missing_column FROM masking_cases'})
        self.assertEqual(status,400);self.assertIn('1054',error['error']);self.assertEqual(progress.history(),[])
    def test_both_focus_questions_submit_through_existing_judge(self):
        for qid in (1,31):
            status,result=self.request('/api/submit',{'question':qid,'sql':get_question(qid).get('solution',get_question(qid)['sql']),'mode':'practice'})
            self.assertEqual(status,200);self.assertTrue(result['passed']);self.assertIsNone(result['session'])
            status,review=self.request(f'/api/review?question={qid}')
            self.assertEqual(status,200);self.assertIn('reference',review)
        self.assertEqual(len(progress.history()),2)
    def test_failed_practice_requires_finish_before_review(self):
        _,result=self.request('/api/submit',{'question':31,'sql':'SELECT 1'})
        self.assertFalse(result['passed']);self.assertEqual(result['feedback']['category'],'read-only / syntax')
        self.assertEqual(self.request('/api/review?question=31')[0],400)
        self.assertEqual(self.request('/api/finish',{'question':31})[0],200)
        self.assertEqual(self.request('/api/review?question=31')[0],200)
    def test_interview_blocks_run_and_hides_feedback_until_review(self):
        _,result=self.request('/api/begin',{'question':31,'mode':'interview'})
        self.assertIsNotNone(result['session']['deadline'])
        self.assertEqual(self.request('/api/run',{'question':31,'sql':'SELECT 1'})[0],400)
        _,result=self.request('/api/submit',{'question':31,'mode':'interview','sql':'SELECT 1'})
        self.assertFalse(result['passed']);self.assertNotIn('feedback',result);self.assertIsNone(result['session'])
        self.assertEqual(self.request('/api/review?question=31')[0],200)
    def test_readonly_protection_and_cross_origin_request_protection(self):
        status,result=self.request('/api/submit',{'question':1,'sql':'DELETE FROM employees'})
        self.assertFalse(result['passed']);self.assertEqual(result['feedback']['category'],'read-only / syntax')
        self.assertEqual(self.request('/api/draft',{'question':31,'sql':'SELECT 1'},headers={'Origin':'https://evil.invalid','X-Practice-Token':self.server.token})[0],403)
        self.assertEqual(self.request('/api/draft',{'question':31,'sql':'SELECT 1'},headers={'Origin':self.base})[0],403)
        self.assertEqual(self.request('/api/questions',headers={'Host':'evil.invalid'})[0],403)
