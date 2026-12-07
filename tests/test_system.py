import sys
import os
import io
import json
import tempfile
import unittest
import time
from pathlib import Path
from contextlib import redirect_stdout,redirect_stderr
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import validate,compare,judge,execute,config,connect,pymysql
from bank import QUESTIONS,alternative,targeted_question
from dataset import data
from oracle import expected
import progress
import practice
import runtime

class JudgeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schemas=config()['schemas']

    def test_all_questions_against_independent_python_oracle_on_four_datasets(self):
        for seed,schema in enumerate(self.schemas):
            for q in QUESTIONS:
                with self.subTest(question=q['id'],dataset=seed):
                    actual=execute(q['sql'],schema)
                    rows=expected(q['id'],seed)
                    self.assertTrue(rows,'Every scenario must exercise a non-empty result')
                    verdict=compare((q['columns'],rows),actual,[])
                    self.assertTrue(verdict['pass_'],verdict)
                    # Verify required sort independently (including MySQL NULL-first).
                    ordered=list(actual[1])
                    for col,direction in reversed(q['order']):
                        i=q['columns'].index(col)
                        ordered.sort(key=lambda row:(row[i] is not None,row[i]),reverse=direction=='desc')
                    self.assertEqual(ordered,list(actual[1]))

    def test_alternative_solutions_pass_on_all_datasets(self):
        for q in QUESTIONS:
            with self.subTest(question=q['id']):
                result=judge(q,alternative(q))
                self.assertTrue(result['pass_'],result)

    def test_hardcoded_visible_result_fails_hidden(self):
        q=QUESTIONS[0]; columns,rows=execute(q['sql'],self.schemas[0])
        def literal(x):
            return str(x) if isinstance(x,int) else "'"+str(x).replace("'","''")+"'"
        unions=['SELECT '+','.join(literal(x)+' AS '+c for c,x in zip(columns,row)) for row in rows]
        result=judge(q,' UNION ALL '.join(unions)+' ORDER BY age DESC')
        self.assertFalse(result['pass_']); self.assertEqual(result['case'],'hidden 1')
        self.assertNotIn('missing',result)

    def test_wrong_age_boundary_fails(self):
        result=judge(QUESTIONS[0],QUESTIONS[0]['sql'].replace('TIMESTAMPDIFF(YEAR,e.birth_date,\'2026-12-07\')','(2026-YEAR(e.birth_date))'))
        self.assertFalse(result['pass_'])

    def test_same_row_language_conjunction_fails(self):
        sql="SELECT e.employee_id,e.name,TIMESTAMPDIFF(YEAR,e.birth_date,'2026-12-07') age,d.department_name FROM employees e JOIN departments d ON d.department_id=e.department_id JOIN languages l ON l.employee_id=e.employee_id WHERE d.department_name='IT' AND l.language='English' AND l.language='Japanese' ORDER BY age DESC"
        result=judge(QUESTIONS[0],sql)
        self.assertFalse(result['pass_']); self.assertEqual(result['category'],'missing rows')

    def test_duplicate_join_fails(self):
        sql="SELECT e.employee_id,e.name,TIMESTAMPDIFF(YEAR,e.birth_date,'2026-12-07') age,d.department_name FROM employees e JOIN departments d ON d.department_id=e.department_id JOIN languages a ON a.employee_id=e.employee_id AND a.language='English' AND a.proficiency='Fluent' JOIN languages b ON b.employee_id=e.employee_id AND b.language='Japanese' AND b.proficiency='Fluent' WHERE d.department_name='IT' AND TIMESTAMPDIFF(YEAR,e.birth_date,'2026-12-07') BETWEEN 25 AND 30 ORDER BY age DESC"
        result=judge(QUESTIONS[0],sql)
        self.assertFalse(result['pass_']); self.assertEqual(result['category'],'duplicate rows')

    def test_order_error_and_age_ties(self):
        q=QUESTIONS[0]
        self.assertEqual(judge(q,q['sql'].replace('age DESC','age ASC'))['category'],'ordering')
        self.assertTrue(judge(q,q['sql']+', e.employee_id DESC')['pass_'])

    def test_column_aliases_and_values(self):
        self.assertEqual(judge(QUESTIONS[0],QUESTIONS[0]['sql'].replace(' AS age',' AS wrong_age').replace('ORDER BY age','ORDER BY wrong_age'))['category'],'column names')
        exp=(['id','value'],[(1,None),(2,3)])
        self.assertEqual(compare(exp,(['id','value'],[(1,None),(2,4)]),[])['category'],'incorrect values')
        self.assertEqual(compare(exp,(['id','value'],[(1,None)]),[])['category'],'missing rows')
        self.assertEqual(compare(exp,(['id','value'],[(1,None),(2,3),(3,4)]),[])['category'],'unexpected rows')

    def test_readonly_ast_rejects_unsafe_queries(self):
        queries=['DELETE FROM employees','UPDATE employees SET name=\'x\'','SELECT 1; SELECT 2',"SELECT * FROM employees INTO OUTFILE 'x'",'SELECT * FROM sql_judge_a.employees','SELECT * FROM mysql.user','SELECT SLEEP(3)','SELECT BENCHMARK(1000000,1+1)',"SELECT LOAD_FILE('x')",'SELECT GET_LOCK(\'x\',9)','SELECT @x:=1','SELECT @@version','SELECT * FROM employees FOR UPDATE','WITH x AS (SELECT 1) DELETE FROM employees','SELECT /*!50000 SLEEP(3) */ 1','SELECT /*+ MAX_EXECUTION_TIME(999999) */ 1','CALL fake()',"SELECT * FROM employees WHERE employee_id IN (SELECT employee_id FROM sql_judge_b.employees)"]
        for sql in queries:
            with self.subTest(query=sql):
                with self.assertRaises(ValueError): validate(sql)

    def test_database_account_denies_writes_even_without_parser(self):
        with connect(schema=self.schemas[0]) as con,con.cursor() as c:
            with self.assertRaises(pymysql.MySQLError): c.execute("UPDATE employees SET name='x' WHERE employee_id=-1")
            with self.assertRaises(pymysql.MySQLError): c.execute('CREATE TABLE forbidden(id INT)')

    def test_cte_and_union_are_allowed(self):
        validate('WITH x AS (SELECT employee_id FROM employees) SELECT employee_id FROM x UNION SELECT employee_id FROM employees')

    def test_runtime_sql_errors_are_reported(self):
        verdict=judge(QUESTIONS[0],'SELECT nonexistent_column FROM employees')
        self.assertEqual(verdict['category'],'execution error'); self.assertIn('1054',verdict['message'])

    def test_execution_timeout(self):
        started=time.monotonic()
        with self.assertRaisesRegex(ValueError,'timeout'):
            execute('SELECT SUM(a.employee_id*b.employee_id+c.employee_id*d.employee_id+e.employee_id*f.employee_id) FROM employees a CROSS JOIN employees b CROSS JOIN employees c CROSS JOIN employees d CROSS JOIN employees e CROSS JOIN employees f',self.schemas[0],timeout_ms=80)
        self.assertLess(time.monotonic()-started,5)
        self.assertEqual(execute('SELECT 1',self.schemas[0])[1],[(1,)])

    def test_row_cap(self):
        with self.assertRaisesRegex(ValueError,'exceeds'):
            execute('SELECT a.employee_id,b.employee_id FROM employees a CROSS JOIN employees b',self.schemas[0])

    def test_targeted_question_templates(self):
        for i,tag in enumerate(['age','duplicates','multi_row','joins','nulls','not_exists','window','cte','dates','aggregation','having','conditional_aggregation','string_patterns']):
            with self.subTest(tag=tag):
                q=targeted_question(31+i,tag,i)
                self.assertTrue(judge(q,q['sql'])['pass_'])

class LearningWorkflow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{'SQL_PRACTICE_PROGRESS':str(Path(self.tmp.name)/'progress.db')})
        self.env.start()
    def tearDown(self):
        self.env.stop(); self.tmp.cleanup()
    def cli(self,*args):
        out=io.StringIO()
        with redirect_stdout(out): result=practice.main(list(args))
        return result,out.getvalue()
    def answer(self,sql):
        path=Path(self.tmp.name)/'answer.sql'; path.write_text(sql,encoding='utf-8'); return str(path)
    def test_review_locked_before_attempt_and_while_active(self):
        with self.assertRaisesRegex(ValueError,'locked'): self.cli('review','1')
        self.cli('begin','1')
        with self.assertRaises(ValueError): self.cli('finish','1')
        with self.assertRaises(ValueError): self.cli('review','1')
        _,out=self.cli('show','1'); self.assertNotIn('EXISTS',out); self.assertNotIn('SELECT',out)
    def test_practice_attempt_feedback_finish_review_and_reset(self):
        path=self.answer('SELECT employee_id,name FROM employees WHERE 1=0')
        status,out=self.cli('submit','1',path)
        self.assertEqual(status,1); self.assertIn('column names',out)
        with self.assertRaises(ValueError): self.cli('review','1')
        self.cli('finish','1'); _,review=self.cli('review','1')
        self.assertIn('Reference solution',review); self.assertIn('Alternative solution',review)
        self.assertEqual(len(progress.history()),1)
        self.cli('reset-progress','--yes'); self.assertEqual(progress.history(),[])
    def test_passing_submission_tracks_completion(self):
        path=self.answer(QUESTIONS[0]['sql'])
        self.cli('begin','1'); status,out=self.cli('submit','1',path)
        self.assertEqual(status,0); self.assertIn('PASS',out); self.assertIsNone(progress.active(1))
        self.cli('review','1'); self.assertTrue(progress.history()[0]['passed'])
    def test_interview_feedback_withheld_until_review(self):
        self.cli('begin','1','--mode','interview','--minutes','10')
        _,out=self.cli('submit','1',self.answer('SELECT 1'))
        self.assertIn('FAIL',out); self.assertNotIn('column names',out); self.assertNotIn('Expected columns',out)
        self.assertIsNone(progress.active(1)); _,out=self.cli('review','1'); self.assertIn('column names',out)
    def test_expired_interview_and_no_mode_switch(self):
        self.cli('begin','1','--mode','interview')
        with self.assertRaises(ValueError): self.cli('submit','1',self.answer('SELECT 1'),'--mode','practice')
        with progress.db() as c: c.execute('UPDATE sessions SET deadline=?',(time.time()-1,))
        self.cli('submit','1',self.answer(QUESTIONS[0]['sql']))
        self.assertEqual(progress.history()[0]['category'],'time limit')
    def test_interview_requires_begin_and_blocks_dry_runs(self):
        path=self.answer('SELECT 1')
        with self.assertRaisesRegex(ValueError,'Begin the timer first'):
            self.cli('submit','1',path,'--mode','interview')
        self.cli('begin','1','--mode','interview')
        with self.assertRaisesRegex(ValueError,'interview is active'):
            self.cli('run',path)
    def test_repeated_failures_generate_targeted_questions(self):
        q=QUESTIONS[0]; s=progress.begin(q,'practice')
        result=dict(pass_=False,category='duplicate rows',message='extra duplicates',case='visible')
        progress.record(q,s,'SELECT 1',result); self.assertFalse(progress.extras())
        progress.record(q,s,'SELECT 1',result)
        self.assertEqual(progress.weakness_counts()['duplicates'],2)
        self.assertEqual(progress.extras()[0]['id'],32)
        self.assertIn('duplicates',progress.extras()[0]['tags'])
    def test_timer_persists_between_commands(self):
        q=QUESTIONS[0]
        first=progress.begin(q,'interview',2); second=progress.begin(q,'interview',100)
        self.assertEqual(first['deadline'],second['deadline']); self.assertEqual(first['id'],second['id'])
    def test_schema_sample_and_history_commands(self):
        _,out=self.cli('schema','employees'); self.assertIn('birth_date',out)
        _,out=self.cli('sample','employees','--limit','2'); self.assertIn('2 row(s)',out)
        _,out=self.cli('history'); self.assertIn('0 row(s)',out)

class ZLifecycle(unittest.TestCase):
    @unittest.skipUnless(config()['backend']=='portable','Only restart the private portable practice instance')
    def test_managed_server_stop_start_preserves_data(self):
        try:
            runtime.stop()
        finally:
            runtime.start()
        result=execute('SELECT COUNT(*) FROM employees',config()['schemas'][0])
        self.assertEqual(result[1][0][0],144)

if __name__=='__main__': unittest.main(verbosity=2)
