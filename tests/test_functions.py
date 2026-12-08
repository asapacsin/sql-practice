import unittest
from bank import get_question,alternative
from engine import judge,config,connect
from function_judge import execute_function,validate_function

class StoredFunctionExercise(unittest.TestCase):
    def test_correct_function_runs_and_masks_parenthesized_digit(self):
        q=get_question(31)
        result=execute_function(q['solution'],config()['schemas'][0])
        values={row[1]:row[2] for row in result[1]}
        self.assertEqual(values['123456(7)'],'******(*)')
        self.assertEqual(values['123456'],'******')
        self.assertEqual(values['1234567'],'1234567')
        self.assertEqual(values['123456(78)'],'123456(78)')
        self.assertEqual(values['123456\n'],'123456\n')
        self.assertIsNone(values[None])
        self.assertTrue(judge(q,q['solution'])['pass_'])
        self.assertTrue(judge(q,alternative(q))['pass_'])
    def test_preserving_check_digit_is_wrong(self):
        q=get_question(31)
        wrong=q['solution'].replace("RETURN '******(*)'","RETURN CONCAT('******(',SUBSTRING(p_text,8,1),')')")
        self.assertFalse(judge(q,wrong)['pass_'])
    def test_function_timeout_and_scratch_cleanup(self):
        source='CREATE FUNCTION mask_sensitive(p_text VARCHAR(500)) RETURNS VARCHAR(500) DETERMINISTIC NO SQL BEGIN WHILE TRUE DO SET p_text=p_text; END WHILE; RETURN p_text; END;'
        with self.assertRaisesRegex(ValueError,'timeout'):
            execute_function(source,config()['schemas'][0],timeout_ms=150)
        with connect('admin') as c,c.cursor() as cur:
            cur.execute("SHOW DATABASES LIKE 'sql_fn_%'");self.assertEqual(cur.fetchall(),())
    def test_no_definer_no_mutations_no_other_function(self):
        for source in ['CREATE DEFINER=root FUNCTION mask_sensitive(p_text VARCHAR(500)) RETURNS VARCHAR(500) DETERMINISTIC NO SQL RETURN p_text;',get_question(31)['solution'].replace('mask_sensitive','another_function'),get_question(31)['solution'].replace('RETURN p_text','DELETE FROM employees; RETURN p_text')]:
            with self.assertRaises(ValueError):validate_function(source)
