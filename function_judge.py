"""Execute one learner function in a disposable schema under a limited account."""
import re
import secrets
import threading
import time
from engine import connect,config,pymysql,TIMEOUT_MS

STARTER='''CREATE FUNCTION mask_sensitive(p_text VARCHAR(500))
RETURNS VARCHAR(500)
DETERMINISTIC
NO SQL
BEGIN
    -- Write your function logic here.
    RETURN NULL;
END;
'''

def validate_function(source):
    if not isinstance(source,str) or len(source)>100000:
        raise ValueError('Function source must be at most 100,000 characters.')
    source=re.sub(r'^\s*DELIMITER\s+\S+\s*$', '',source,flags=re.M).strip()
    source=re.sub(r'(?:\$\$|//)\s*$',';',source)
    if '/*!' in source or '/*+' in source:
        raise ValueError('Executable comments and optimizer hints are not allowed.')
    signature=r'\A\s*CREATE\s+FUNCTION\s+`?mask_sensitive`?\s*\(\s*p_text\s+VARCHAR\s*\(\s*500\s*\)\s*\)\s*RETURNS\s+VARCHAR\s*\(\s*500\s*\)'
    match=re.match(signature,source,re.I)
    if not match:
        raise ValueError('Submit CREATE FUNCTION mask_sensitive(p_text VARCHAR(500)) RETURNS VARCHAR(500), followed by DETERMINISTIC NO SQL and your function body.')
    # Tokenize rather than inspect quoted strings: regex/text can contain punctuation.
    import sqlglot
    tokens=sqlglot.Tokenizer(dialect='mysql').tokenize(source)
    words=[token.text.upper() for token in tokens if token.token_type.name not in ('STRING','NATIONAL_STRING','RAW_STRING','IDENTIFIER')]
    blocked={'DEFINER','SLEEP','BENCHMARK','LOAD_FILE','GET_LOCK','RELEASE_LOCK','SYS_EXEC','SYS_EVAL','PREPARE','EXECUTE','CALL','GRANT','REVOKE','GLOBAL','SESSION','USE','CREATE','DROP','ALTER','INSERT','UPDATE','DELETE','TRUNCATE','OUTFILE','DUMPFILE'}
    for word in words[1:]:
        if word in blocked:
            raise ValueError(f'{word} is outside this pure string-function exercise.')
    if '@' in ''.join(token.text for token in tokens if token.token_type.name not in ('STRING','IDENTIFIER')):
        raise ValueError('Session and user variables are not allowed; declare local variables instead.')
    header=source[match.end():]
    if not re.match(r'\s+DETERMINISTIC\s+NO\s+SQL\s+(?:SQL\s+SECURITY\s+INVOKER\s+)?(?:RETURN\b|BEGIN\b)',header,re.I):
        raise ValueError('Use DETERMINISTIC NO SQL, optionally SQL SECURITY INVOKER, followed by RETURN or BEGIN ... END.')
    return source

def execute_function(source,schema,timeout_ms=TIMEOUT_MS):
    source=validate_function(source)
    suffix=secrets.token_hex(8); scratch='sql_fn_'+suffix; user='fn_'+suffix
    password=secrets.token_urlsafe(24); worker=None; timer=None
    with connect('admin') as admin,admin.cursor() as c:
        c.execute(f'CREATE DATABASE `{scratch}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs')
        try:
            c.execute('CREATE USER %s@\'%%\' IDENTIFIED BY %s',(user,password))
            c.execute(f'GRANT CREATE ROUTINE,ALTER ROUTINE,EXECUTE ON `{scratch}`.* TO %s@\'%%\'',(user,))
            cfg=config()
            worker=pymysql.connect(host=cfg['host'],port=cfg['port'],user=user,password=password,database=scratch,charset='utf8mb4',autocommit=True,connect_timeout=4,read_timeout=6)
            expired=threading.Event()
            def cancel():
                expired.set()
                try:
                    with connect('admin') as killer,killer.cursor() as kc:
                        kc.execute(f'KILL CONNECTION {worker.thread_id()}')
                except pymysql.MySQLError:
                    pass
            timer=threading.Timer(timeout_ms/1000,cancel);timer.daemon=True;timer.start()
            with worker.cursor() as wc:
                wc.execute(f'SET SESSION max_execution_time={int(timeout_ms)}')
                wc.execute(source)
                wc.execute('START TRANSACTION READ ONLY')
                c.execute(f'SELECT case_id,input_text FROM `{schema}`.masking_cases ORDER BY case_id')
                inputs=c.fetchall(); rows=[]
                for cid,text in inputs:
                    wc.execute('SELECT %s case_id,%s input_text,mask_sensitive(%s) masked_text',(cid,text,text))
                    rows.append(wc.fetchone())
            if expired.is_set():
                raise ValueError('Function execution timeout.')
            return ['case_id','input_text','masked_text'],rows
        except pymysql.MySQLError as exc:
            if timer is not None and expired.is_set():
                raise ValueError('Function execution timeout.') from exc
            raise ValueError(f'MySQL {exc.args[0]}: {exc.args[1]}') from exc
        finally:
            if timer:timer.cancel()
            if worker:worker.close()
            c.execute(f'DROP DATABASE IF EXISTS `{scratch}`')
            c.execute('DROP USER IF EXISTS %s@\'%%\'',(user,))
