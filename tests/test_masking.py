import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from bank import get_question,targeted_question
from engine import judge,execute,config
import test_system
import practice
import progress
import runtime

class MaskingJudge(unittest.TestCase):
    def test_incorrect_masks_fail(self):
        q=get_question(31)
        for expr in ['input_text',"REGEXP_REPLACE(input_text,'[0-9]{6}','******')","REGEXP_REPLACE(input_text,'[0-9]+','******')","CASE WHEN input_text REGEXP '^[0-9]{6}$' THEN '******' ELSE input_text END"]:
            with self.subTest(expression=expr):
                sql=f'SELECT case_id,input_text,{expr} masked_text FROM masking_cases ORDER BY case_id'
                self.assertFalse(judge(q,sql)['pass_'])

    def test_visible_hardcoding_fails_hidden(self):
        q=get_question(31)
        columns,rows=execute(q['sql'],config()['schemas'][0])
        # Let MySQL safely quote embedded newlines and Unicode for this regression.
        from engine import connect
        with connect(schema=config()['schemas'][0]) as con:
            query=' UNION ALL '.join('SELECT '+','.join(con.escape(value)+' AS '+column for column,value in zip(columns,row)) for row in rows)+' ORDER BY case_id'
        verdict=judge(q,query)
        self.assertFalse(verdict['pass_']); self.assertEqual(verdict['case'],'hidden 1')

    def test_upgrade_is_idempotent(self):
        self.assertEqual(runtime.upgrade(),0)

class InteractiveWorkflow(unittest.TestCase):
    setUp=test_system.LearningWorkflow.setUp
    tearDown=test_system.LearningWorkflow.tearDown
    cli=test_system.LearningWorkflow.cli
    answer=test_system.LearningWorkflow.answer
    def test_masking_review_stays_locked(self):
        with self.assertRaises(ValueError): self.cli('review','31')
        _,out=self.cli('show','31')
        self.assertIn('six ASCII digits',out); self.assertNotIn('REGEXP_REPLACE',out)

    def test_interactive_masking_pass(self):
        draft_root=Path(self.tmp.name)
        lines=[get_question(31)['sql'],'/submit']
        with patch.object(practice,'ROOT',draft_root),patch('builtins.input',side_effect=lines):
            status,out=self.cli('solve','31')
        self.assertEqual(status,0); self.assertIn('PASS',out)
        self.assertEqual(progress.history()[0]['question_id'],31)

    def test_interactive_employee_pass(self):
        with patch.object(practice,'ROOT',Path(self.tmp.name)),patch('builtins.input',side_effect=[get_question(1)['sql'],'/submit']):
            status,out=self.cli('solve','1')
        self.assertEqual(status,0); self.assertIn('PASS',out)

    def test_interactive_retry_run_clear_and_quit(self):
        commands=['SELECT 1','/run','/submit','/clear','SELECT 2','/quit']
        with patch.object(practice,'ROOT',Path(self.tmp.name)),patch('builtins.input',side_effect=commands):
            status,out=self.cli('solve','31')
        self.assertEqual(status,0); self.assertIn('FAIL',out); self.assertIn('1 row(s)',out)
        self.assertIn('Draft cleared',out); self.assertIsNotNone(progress.active(31))
        self.assertEqual((Path(self.tmp.name)/'.state/drafts/question31.sql').read_text().strip(),'SELECT 2')

    def test_old_generated_question_is_preserved_when_id_reserved(self):
        q=targeted_question(31,'duplicates',0)
        with progress.db() as c:
            c.execute('INSERT INTO generated VALUES (31,?,?,?)',('duplicates',0,json.dumps(q)))
            c.execute("INSERT INTO sessions(question_id,mode,started) VALUES(31,'practice',1)")
        extras=progress.extras()
        self.assertEqual(extras[0]['id'],32)
        self.assertEqual(extras[0]['title'],q['title'])
        self.assertIsNotNone(progress.active(32)); self.assertIsNone(progress.active(31))

    def test_masking_failures_generate_more_masking_practice(self):
        q=get_question(31); s=progress.begin(q,'practice')
        verdict=dict(pass_=False,category='incorrect values',message='mismatch',case='visible')
        progress.record(q,s,'SELECT 1',verdict); progress.record(q,s,'SELECT 1',verdict)
        generated=progress.extras()[0]
        self.assertIn('string_patterns',generated['tags'])
        self.assertTrue(judge(generated,generated['sql'])['pass_'])
