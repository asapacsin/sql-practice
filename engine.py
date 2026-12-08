"""Read-only query execution and multiset/order-aware judging."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'.vendor'))
import json
import threading
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
import pymysql
import sqlglot
from sqlglot import exp
from dataset import TABLES

STATE=ROOT/'.state'
CONFIG=STATE/'connection.json'
TIMEOUT_MS=2500
MAX_ROWS=5000

def config():
    if not CONFIG.exists():
        raise ValueError('Database is not initialized. Run: python practice.py setup')
    return json.loads(CONFIG.read_text())

def connect(role='reader',schema=None):
    cfg=config()
    return pymysql.connect(host=cfg['host'],port=cfg['port'],user=cfg[role]['user'],password=cfg[role]['password'],database=schema,charset='utf8mb4',autocommit=True,connect_timeout=4,read_timeout=6,write_timeout=4)

def validate(sql):
    if len(sql)>100000:
        raise ValueError('Query exceeds 100 KB.')
    # Reject executable MySQL version comments before parsing.
    if '/*!' in sql or '/*+' in sql:
        raise ValueError('Executable comments and optimizer hints are not allowed.')
    try:
        statements=sqlglot.parse(sql,read='mysql',error_level=sqlglot.ErrorLevel.RAISE)
    except Exception as exc:
        raise ValueError(f'SQL parse error: {exc}') from exc
    if len(statements)!=1 or not isinstance(statements[0],(exp.Select,exp.Union,exp.Intersect,exp.Except)):
        raise ValueError('Submit exactly one SELECT query (WITH and set operations are allowed).')
    tree=statements[0]
    forbidden={'Insert','Update','Delete','Create','Drop','Alter','Command','Transaction','Commit','Rollback','Into','Lock','Set','Use','Grant','Revoke','Copy','LoadData','Execute','Pragma','PropertyEQ','Parameter','SessionParameter'}
    for node in tree.walk():
        if type(node).__name__ in forbidden:
            raise ValueError(f'Read-only restriction: {type(node).__name__} is not allowed.')
        if isinstance(node,exp.Table) and (node.db or node.catalog):
            raise ValueError('Schema-qualified tables are not allowed; use the practice tables directly.')
        if isinstance(node,exp.Column) and (node.db or node.catalog):
            raise ValueError('Schema-qualified columns are not allowed.')
        if isinstance(node,exp.Func):
            name=node.name.upper() if isinstance(node,exp.Anonymous) else node.sql_name().upper()
            if name in {'SLEEP','BENCHMARK','LOAD_FILE','GET_LOCK','RELEASE_LOCK','RELEASE_ALL_LOCKS','IS_FREE_LOCK','IS_USED_LOCK','MASTER_POS_WAIT','SOURCE_POS_WAIT','WAIT_FOR_EXECUTED_GTID_SET','SYS_EXEC','SYS_EVAL'}:
                raise ValueError(f'Function {name} is not allowed.')
            if isinstance(node,exp.Anonymous) and name not in {'TIMESTAMPDIFF','DATE_FORMAT','IFNULL','DAYOFYEAR','DAYOFWEEK','WEEKDAY','QUARTER','YEARWEEK','STR_TO_DATE','TO_DAYS','FROM_DAYS','LAST_DAY','DATEDIFF','DATE_ADD','DATE_SUB','MOD','GROUP_CONCAT','JSON_ARRAYAGG','JSON_OBJECTAGG','FIELD','FIND_IN_SET'}:
                raise ValueError(f'Function {name} is not in the read-only allowlist.')
    ctes={x.alias_or_name.lower() for x in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if table.name.lower() not in set(TABLES)|ctes:
            raise ValueError(f'Unknown or restricted table: {table.name}')
    return tree

def execute(sql,schema,timeout_ms=TIMEOUT_MS,validated=False):
    if not validated:
        validate(sql)
    con=connect(schema=schema)
    expired=threading.Event()
    def kill():
        expired.set()
        try:
            with connect('admin') as admin,admin.cursor() as cur:
                cur.execute(f'KILL QUERY {con.thread_id()}')
        except pymysql.MySQLError:
            pass
    timer=threading.Timer(timeout_ms/1000+0.25,kill)
    timer.daemon=True
    try:
        with con.cursor() as cur:
            cur.execute(f'SET SESSION max_execution_time={int(timeout_ms)}')
            cur.execute('SET SESSION cte_max_recursion_depth=1000')
            cur.execute('SET SESSION lock_wait_timeout=2')
            cur.execute('START TRANSACTION READ ONLY')
        timer.start()
        with con.cursor(pymysql.cursors.SSCursor) as cur:
            cur.execute(sql)
            columns=[d[0] for d in cur.description]
            rows=[]
            for row in cur:
                rows.append(row)
                if len(rows)>MAX_ROWS:
                    kill()
                    raise ValueError(f'Result exceeds {MAX_ROWS} rows; narrow the result.')
            if expired.is_set():
                raise ValueError(f'Execution timeout ({timeout_ms} ms).')
            return columns,rows
    except pymysql.MySQLError as exc:
        if expired.is_set() or exc.args[0] in (3024,1317,2013):
            raise ValueError(f'Execution timeout ({timeout_ms} ms).') from exc
        raise ValueError(f'MySQL {exc.args[0]}: {exc.args[1]}') from exc
    finally:
        timer.cancel()
        con.close()

def canonical(value):
    if value is None:
        return ('null',)
    if isinstance(value,(int,float,Decimal)):
        return ('number',Decimal(str(value)).normalize())
    if isinstance(value,(date,datetime)):
        return ('text',value.isoformat(sep=' ') if isinstance(value,datetime) else value.isoformat())
    if isinstance(value,bytes):
        return ('bytes',value.hex())
    return ('text',str(value))

def compare(expected,actual,order):
    ec,er=expected; ac,ar=actual
    if ec!=ac:
        return dict(pass_=False,category='column names',message=f'Expected columns {ec}; received {ac}.')
    e=[tuple(map(canonical,row)) for row in er]
    a=[tuple(map(canonical,row)) for row in ar]
    expected_counts=Counter(e); actual_counts=Counter(a)
    missing=expected_counts-actual_counts; extra=actual_counts-expected_counts
    if missing or extra:
        duplicates=sum(max(0,count-expected_counts[row]) for row,count in actual_counts.items() if expected_counts[row]>0)
        category='duplicate rows' if duplicates else 'incorrect values' if missing and extra else 'missing rows' if missing else 'unexpected rows'
        def samples(counter):
            return [[str(v) if isinstance(v,(Decimal,date,datetime)) else v for v in (er[e.index(row)] if row in e else ar[a.index(row)])] for row in list(counter)[:3]]
        return dict(pass_=False,category=category,message=f'{sum(missing.values())} missing row(s); {sum(extra.values())} unexpected row(s); {duplicates} excess duplicate row(s).',missing=samples(missing),unexpected=samples(extra))
    # Compare ordered key sequences, preserving arbitrary order within ties.
    if order:
        indices=[ec.index(c) for c,_ in order]
        if [tuple(row[i] for i in indices) for row in a]!=[tuple(row[i] for i in indices) for row in e]:
            return dict(pass_=False,category='ordering',message='Rows are correct, but required sort order is incorrect.')
    return dict(pass_=True,category='correct',message='All columns, values, row multiplicities and required ordering match.')

def judge(q,sql):
    try:
        if q.get('kind')=='function':
            from function_judge import validate_function
            validate_function(sql)
        else:
            validate(sql)
    except ValueError as exc:
        return dict(pass_=False,category='read-only / syntax',message=str(exc),case='validation')
    for index,schema in enumerate(config()['schemas']):
        try:
            expected=execute(q['sql'],schema)
            if q.get('kind')=='function':
                from function_judge import execute_function
                actual=execute_function(sql,schema)
            else:
                actual=execute(sql,schema,validated=True)
            result=compare(expected,actual,q['order'])
        except ValueError as exc:
            result=dict(pass_=False,category='execution error',message=str(exc))
        if not result['pass_']:
            result['case']='visible' if index==0 else f'hidden {index}'
            if index:
                result.pop('missing',None); result.pop('unexpected',None)
                if result['category']!='execution error':
                    result['message']=f"Hidden dataset mismatch: {result['category']}. Hidden rows are not disclosed."
            return result
    return dict(pass_=True,category='correct',message=f"PASS on visible + {len(config()['schemas'])-1} hidden datasets.",case='all')
