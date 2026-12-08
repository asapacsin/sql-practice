"""Local server lifecycle. Existing servers use explicit connection settings."""
import os
import json
import secrets
import shutil
import socket
import subprocess
from pathlib import Path
import time
from engine import ROOT,STATE,CONFIG,connect,pymysql
from dataset import populate,masking_data,DDL

def save(cfg):
    STATE.mkdir(exist_ok=True)
    CONFIG.write_text(json.dumps(cfg,indent=2))

def portable_binary():
    candidates=list((ROOT/'.runtime').glob('mysql-8.0.*/bin/mysqld.exe'))
    found=shutil.which('mysqld')
    if candidates:
        return candidates[0]
    if found:
        return Path(found)
    raise ValueError('No MySQL 8.0 server found. On Windows run: .\\bootstrap.ps1. Or use --docker / --existing.')

def wait_server(cfg,seconds=45):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        try:
            con=connect('admin'); con.close(); return
        except pymysql.MySQLError:
            time.sleep(.4)
    raise ValueError('MySQL did not become ready. Check .runtime/mysql-error.log or docker logs sql-interview-mysql.')

def launch(cfg):
    if cfg['backend']=='existing':
        wait_server(cfg,3); return
    if cfg['backend']=='docker':
        run=subprocess.run(['docker','start','sql-interview-mysql'],capture_output=True,text=True)
        if run.returncode:
            raise ValueError(run.stderr.strip())
    else:
        binary=portable_binary()
        options=[str(binary),'--defaults-file='+str(ROOT/'.runtime'/'my.ini')]
        # No service installation or administrator rights are needed.
        if os.name=='nt':
            # Start-Process detaches the server from the short-lived CLI process.
            exe=str(binary).replace("'","''")
            arg=('"'+options[1]+'"').replace("'","''")
            script=f"Start-Process -FilePath '{exe}' -ArgumentList '{arg}' -WindowStyle Hidden"
            subprocess.run(['powershell','-NoProfile','-Command',script],check=True,capture_output=True)
        else:
            with (ROOT/'.runtime'/'launcher.log').open('ab') as log:
                subprocess.Popen(options,stdout=log,stderr=log,start_new_session=True)
    wait_server(cfg)

def setup(existing=False,host='127.0.0.1',port=3307,user='root',docker=False):
    if CONFIG.exists():
        cfg=json.loads(CONFIG.read_text())
        if cfg.get('ready'):
            raise ValueError('Already initialized. Use start; setup never overwrites an existing database.')
        try:
            wait_server(cfg,3)
        except ValueError:
            if cfg['backend']=='existing':
                raise
            launch(cfg)
        return provision(cfg,resume=True)
    STATE.mkdir(exist_ok=True)
    cfg=dict(host=host,port=port,backend='existing' if existing else 'docker' if docker else 'portable',admin=dict(user=user,password=os.environ.get('MYSQL_ADMIN_PASSWORD','') if existing else secrets.token_urlsafe(24)),reader=dict(user='practice_reader',password=secrets.token_urlsafe(24)),schemas=['sql_practice','sql_judge_a','sql_judge_b','sql_judge_c'])
    if not existing:
        with socket.socket() as sock:
            if sock.connect_ex((host,port))==0:
                raise ValueError(f'Port {port} is in use. Choose --port or reuse MySQL with --existing.')
    save(cfg)
    try:
        if docker:
            command=['docker','run','-d','--name','sql-interview-mysql','-p',f'127.0.0.1:{port}:3306','-e','MYSQL_ROOT_HOST=%','-e',f"MYSQL_ROOT_PASSWORD={cfg['admin']['password']}",'-v','sql-interview-data:/var/lib/mysql','mysql:8.0.46']
            proc=subprocess.run(command,capture_output=True,text=True)
            if proc.returncode:
                raise ValueError(proc.stderr)
            wait_server(cfg,90)
        elif not existing:
            binary=portable_binary()
            version=subprocess.check_output([str(binary),'--version'],text=True)
            if '8.0.' not in version:
                raise ValueError('A MySQL 8.0 server is required.')
            runtime=ROOT/'.runtime'; datadir=runtime/'data'
            if datadir.exists():
                raise ValueError('Unconfigured MySQL data directory exists. Preserve it and use recovery instructions in README.')
            datadir.mkdir()
            ini=f"[mysqld]\nbasedir={binary.parent.parent.as_posix()}\ndatadir={datadir.as_posix()}\nport={port}\nbind-address=127.0.0.1\nmysqlx=0\nskip-log-bin\nlocal-infile=0\nsecure-file-priv=NULL\nlog-error={(runtime/'mysql-error.log').as_posix()}\npid-file={(runtime/'mysql.pid').as_posix()}\ninnodb-buffer-pool-size=64M\nmax-connections=30\n"
            (runtime/'my.ini').write_text(ini)
            init=subprocess.run([str(binary),'--defaults-file='+str(runtime/'my.ini'),'--initialize-insecure'],capture_output=True,text=True)
            if init.returncode:
                raise ValueError(init.stderr+' See .runtime/mysql-error.log')
            password=cfg['admin']['password']; cfg['admin']['password']=''; save(cfg)
            launch(cfg)
            with connect('admin') as con,con.cursor() as c:
                c.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s",(password,))
            cfg['admin']['password']=password; save(cfg)
        else:
            wait_server(cfg,3)
        return provision(cfg)
    except Exception:
        # Retain connection information for recovery; never delete user databases.
        raise
    return cfg

def provision(cfg,resume=False):
    if cfg['backend']=='portable' and not cfg['admin']['password']:
        password=secrets.token_urlsafe(24)
        with connect('admin') as con,con.cursor() as c:
            c.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s",(password,))
        cfg['admin']['password']=password; save(cfg)
    with connect('admin') as con,con.cursor() as c:
        c.execute('SELECT VERSION()'); version=c.fetchone()[0]
        if not version.startswith('8.0.'):
            raise ValueError(f'MySQL 8.0 required; found {version}.')
        c.execute('SHOW DATABASES'); present={row[0] for row in c.fetchall()}
        owned=set(cfg.get('created_schemas',[]))
        if present.intersection(set(cfg['schemas'])-owned):
            raise ValueError('Practice schema names already exist; refusing to overwrite.')
        if cfg['backend']=='existing' and not cfg.get('reader_created'):
            cfg['reader']['user']='practice_'+secrets.token_hex(4); save(cfg)
        if not cfg.get('reader_created'):
            c.execute('CREATE USER %s@\'%%\' IDENTIFIED BY %s',(cfg['reader']['user'],cfg['reader']['password']))
            cfg['reader_created']=True; save(cfg)
        for seed,schema in enumerate(cfg['schemas']):
            if schema not in present:
                cfg.setdefault('created_schemas',[]).append(schema); save(cfg)
                populate(con,schema,seed)
            else:
                from dataset import data,TABLES
                c.execute(f'SHOW TABLES FROM `{schema}`')
                if {r[0] for r in c.fetchall()}!=set(TABLES):
                    raise ValueError(f'Incomplete schema {schema}; preserve the data and follow README recovery instructions.')
                for table,rows in data(seed).items():
                    c.execute(f'SELECT COUNT(*) FROM `{schema}`.`{table}`')
                    if c.fetchone()[0]!=len(rows):
                        raise ValueError(f'Incomplete schema {schema}; row counts differ. See README recovery instructions.')
            c.execute(f'GRANT SELECT ON `{schema}`.* TO %s@\'%%\'',(cfg['reader']['user'],))
    cfg['version']=version; cfg['ready']=True; save(cfg)
    return cfg

def start():
    cfg=json.loads(CONFIG.read_text())
    try:
        with connect('admin') as con:
            pass
    except pymysql.MySQLError:
        launch(cfg)
    return cfg

def upgrade():
    """Add the masking exercise to installations created before Question 31."""
    cfg=json.loads(CONFIG.read_text())
    added=0
    with connect('admin') as con,con.cursor() as c:
        for seed,schema in enumerate(cfg['schemas']):
            c.execute(f'USE `{schema}`')
            c.execute("SHOW TABLES LIKE 'masking_cases'")
            if not c.fetchone():
                c.execute(DDL[-1]); added+=1
            c.execute('SELECT case_id,input_text FROM masking_cases ORDER BY case_id')
            existing=list(c.fetchall()); expected=masking_data(seed)
            expected_map=dict(expected)
            if any(cid not in expected_map or expected_map[cid]!=text for cid,text in existing):
                raise ValueError(f'{schema}.masking_cases differs from the practice dataset; preserving it rather than overwriting.')
            existing_ids={row[0] for row in existing}
            missing=[row for row in expected if row[0] not in existing_ids]
            if missing:
                c.executemany('INSERT INTO masking_cases VALUES (%s,%s)',missing)
    return added

def stop():
    cfg=json.loads(CONFIG.read_text())
    if cfg['backend']=='existing':
        raise ValueError('The reused MySQL server is externally managed; this CLI will not stop it.')
    with connect('admin') as con,con.cursor() as c:
        c.execute('SHUTDOWN')
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        try:
            with connect('admin'):
                pass
        except pymysql.MySQLError:
            return
        time.sleep(.25)
    raise ValueError('MySQL shutdown is still in progress. Check its server log.')
