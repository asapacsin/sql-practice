"""Local-only interview editor. Standard library HTTP; existing MySQL judge."""
import argparse
import json
import secrets
import threading
import time
import webbrowser
from datetime import date,datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from bank import QUESTIONS,get_question,alternative
from dataset import TABLES
from engine import ROOT,config,connect,execute,judge
import progress

WEB=Path(__file__).resolve().parent/'web'
WRITE_LOCK=threading.RLock()

def json_default(value):
    if isinstance(value,(date,datetime)):
        return value.isoformat()
    if isinstance(value,Decimal):
        return int(value) if value==value.to_integral() else float(value)
    raise TypeError(type(value).__name__)

def question(qid):
    return get_question(int(qid),progress.extras())

def draft_path(qid):
    return ROOT/'.state'/'drafts'/f'question{int(qid)}.sql'

def save_draft(qid,sql):
    if not isinstance(sql,str) or len(sql)>100000:
        raise ValueError('SQL must be text of at most 100,000 characters.')
    question(qid)
    with WRITE_LOCK:
        path=draft_path(qid); path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(sql,encoding='utf-8')

def public_question(q):
    path=draft_path(q['id'])
    return {key:q[key] for key in ['id','level','title','task','columns','minutes']} | {
        'draft':path.read_text(encoding='utf-8') if path.exists() else '',
        'session':progress.active(q['id']),
        'tables':(['masking_cases'] if 'string_patterns' in q['tags'] else ['employees','departments','languages'] if q['id']==1 else TABLES),
        'attempts':progress.history(q['id']),
        'kind':q.get('kind','query'),
        'starter':__import__('function_judge').STARTER if q.get('kind')=='function' else '-- Write your SQL here.\n\n',
    }

def interview_active():
    with progress.db() as c:
        return bool(c.execute("SELECT 1 FROM sessions WHERE mode='interview' AND finished IS NULL").fetchone())

def begin(q,body):
    minutes=body.get('minutes')
    if minutes is not None and (not isinstance(minutes,(int,float)) or not 0<minutes<=240):
        raise ValueError('Choose an interview duration between 0 and 240 minutes.')
    mode=body.get('mode','practice')
    if mode not in ('practice','interview'):
        raise ValueError('Unknown mode.')
    return progress.begin(q,mode,minutes)

def submit(q,body):
    sql=body.get('sql','')
    if not isinstance(sql,str) or not sql.strip():
        raise ValueError('Write your SQL before submitting.')
    save_draft(q['id'],sql)
    with WRITE_LOCK:
        session=progress.active(q['id'])
        if not session:
            if body.get('mode')=='interview':
                raise ValueError('Start the interview timer before submitting.')
            session=begin(q,body)
        submitted=time.time()
        if session['deadline'] and submitted>session['deadline']:
            verdict=dict(pass_=False,category='time limit',message='Interview time limit exceeded; query was not evaluated.',case='timer')
        else:
            verdict=judge(q,sql)
        aid,generated=progress.record(q,session,sql,verdict,submitted)
        response={'passed':verdict['pass_'],'attempt_id':aid,'elapsed':submitted-session['started'],
            'session':progress.active(q['id']),'generated':generated,'mode':session['mode']}
        if session['mode']=='practice' or verdict['pass_']:
            response['feedback']=verdict
        else:
            response['message']='Interview completed. Open Review for feedback.'
        return response

def review(q):
    attempt=progress.review_attempt(q['id'])
    from practice import REVIEW_NOTES
    return {'attempt_id':attempt['id'],'passed':bool(attempt['passed']),
        'sql':attempt['sql'],'feedback':json.loads(attempt['feedback']),
        'notes':[REVIEW_NOTES[tag] for tag in q['tags'] if tag in REVIEW_NOTES],
        'reference':q.get('solution',q['sql']),'alternative':alternative(q)}

class PracticeServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,address):
        super().__init__(address,Handler)
        self.token=secrets.token_urlsafe(32)

class Handler(BaseHTTPRequestHandler):
    server_version='SQLPractice/1.0'
    def log_message(self,*args):
        pass
    def respond(self,payload,status=200,content_type='application/json; charset=utf-8'):
        if isinstance(payload,(dict,list)):
            payload=json.dumps(payload,default=json_default,ensure_ascii=False).encode('utf-8')
        elif isinstance(payload,str):
            payload=payload.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers(); self.wfile.write(payload)
    def valid_host(self):
        return self.headers.get('Host') in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
    def do_GET(self):
        if not self.valid_host():
            return self.respond({'error':'Local host required.'},403)
        url=urlparse(self.path); params=parse_qs(url.query)
        try:
            if url.path=='/':
                html=(WEB/'index.html').read_text(encoding='utf-8').replace('__CSRF_TOKEN__',self.server.token)
                return self.respond(html,content_type='text/html; charset=utf-8')
            if url.path in ('/app.js','/style.css'):
                file=WEB/url.path[1:]
                return self.respond(file.read_bytes(),content_type='application/javascript; charset=utf-8' if file.suffix=='.js' else 'text/css; charset=utf-8')
            if url.path=='/api/health':
                return self.respond({'app':'sql-practice','ready':True})
            if url.path=='/api/questions':
                return self.respond([{'id':q['id'],'title':q['title'],'level':q['level']} for q in QUESTIONS+progress.extras()])
            q=question(params.get('question',['1'])[0])
            if url.path=='/api/question':
                return self.respond(public_question(q))
            if url.path=='/api/schema':
                result=[]
                with connect(schema=config()['schemas'][0]) as con,con.cursor() as c:
                    for table in public_question(q)['tables']:
                        c.execute(f'SHOW COLUMNS FROM `{table}`')
                        result.append({'name':table,'columns':[{'name':r[0],'type':r[1],'nullable':r[2]=='YES','key':r[3]} for r in c.fetchall()]})
                return self.respond(result)
            if url.path=='/api/sample':
                table=params.get('table',['employees'])[0]
                if table not in TABLES:
                    raise ValueError('Unknown practice table.')
                with connect(schema=config()['schemas'][0]) as con,con.cursor() as c:
                    c.execute(f'SHOW COLUMNS FROM `{table}`'); columns=[r[0] for r in c.fetchall()]
                cols,rows=execute(f'SELECT * FROM `{table}` ORDER BY '+','.join(f'`{col}`' for col in columns)+' LIMIT 30',config()['schemas'][0])
                return self.respond({'columns':cols,'rows':rows})
            if url.path=='/api/history':
                return self.respond(progress.history(q['id']))
            if url.path=='/api/review':
                return self.respond(review(q))
            return self.respond({'error':'Not found.'},404)
        except ValueError as exc:
            self.respond({'error':str(exc)},400)
        except Exception as exc:
            self.respond({'error':str(exc)},503)
    def do_POST(self):
        if not self.valid_host():
            return self.respond({'error':'Local host required.'},403)
        expected_origins={f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}
        if self.headers.get('Origin') not in expected_origins or self.headers.get('X-Practice-Token')!=self.server.token:
            return self.respond({'error':'Open the local practice page to use this API.'},403)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=600000:
                raise ValueError('Request too large or empty.')
            body=json.loads(self.rfile.read(length))
            if not isinstance(body,dict):
                raise ValueError('A JSON object is required.')
            q=question(body.get('question',1))
            path=urlparse(self.path).path
            if path=='/api/draft':
                save_draft(q['id'],body.get('sql','')); return self.respond({'saved':True})
            if path=='/api/begin':
                return self.respond({'session':begin(q,body)})
            if path=='/api/submit':
                return self.respond(submit(q,body))
            if path=='/api/run':
                if interview_active():
                    raise ValueError('Run is unavailable during an interview. Submit when ready.')
                sql=body.get('sql',''); save_draft(q['id'],sql)
                if not sql.strip():
                    raise ValueError('Write your SQL before running it.')
                started=time.monotonic()
                if q.get('kind')=='function':
                    from function_judge import execute_function
                    columns,rows=execute_function(sql,config()['schemas'][0])
                else:
                    columns,rows=execute(sql,config()['schemas'][0])
                return self.respond({'columns':columns,'rows':rows,'execution_ms':round((time.monotonic()-started)*1000)})
            if path=='/api/finish':
                progress.finish(q['id']); return self.respond({'finished':True})
            return self.respond({'error':'Not found.'},404)
        except (ValueError,TypeError) as exc:
            self.respond({'error':str(exc)},400)
        except Exception as exc:
            self.respond({'error':str(exc)},503)

def serve(port=8765,open_browser=True,qid=31):
    from urllib.request import urlopen
    url=f'http://127.0.0.1:{port}/?question={int(qid)}'
    try:
        server=PracticeServer(('127.0.0.1',port))
    except OSError:
        try:
            with urlopen(f'http://127.0.0.1:{port}/api/health',timeout=2) as response:
                if json.load(response).get('app')!='sql-practice':
                    raise ValueError('Another application is using this port.')
        except Exception as exc:
            raise ValueError(f'Port {port} is in use. Choose another --port.') from exc
        if open_browser:
            webbrowser.open(url)
        print('SQL practice is already running: '+url,flush=True); return
    print('SQL practice editor: '+url,flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8765); parser.add_argument('--question',type=int,default=31); parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    import runtime
    runtime.start(); runtime.upgrade(); serve(args.port,not args.no_browser,args.question)
