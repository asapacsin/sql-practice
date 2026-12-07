"""Local learning history. SQLite comes with Python; it is not the query engine."""
import json
import os
import sqlite3
import time
from pathlib import Path
from collections import Counter
from contextlib import contextmanager
from engine import STATE
from bank import targeted_question,QUESTIONS

@contextmanager
def db():
    path=Path(os.environ.get('SQL_PRACTICE_PROGRESS',str(STATE/'progress.sqlite3')))
    path.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(path)
    con.row_factory=sqlite3.Row
    con.executescript('''
    CREATE TABLE IF NOT EXISTS sessions (
      id INTEGER PRIMARY KEY, question_id INTEGER NOT NULL, mode TEXT NOT NULL,
      started REAL NOT NULL, deadline REAL, finished REAL, passed INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS attempts (
      id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL, question_id INTEGER NOT NULL,
      submitted REAL NOT NULL, elapsed REAL NOT NULL, sql TEXT NOT NULL,
      passed INTEGER NOT NULL, category TEXT NOT NULL, feedback TEXT NOT NULL, tags TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS generated (
      id INTEGER PRIMARY KEY, target TEXT NOT NULL, variant INTEGER NOT NULL, question TEXT NOT NULL);
    ''')
    try:
        with con:
            # Reserve new built-in IDs without losing older generated exercises.
            reserved={q['id'] for q in QUESTIONS}
            for old_id,payload in con.execute('SELECT id,question FROM generated').fetchall():
                if old_id in reserved:
                    new_id=max(max(reserved),con.execute('SELECT COALESCE(MAX(id),0) FROM generated').fetchone()[0])+1
                    q=json.loads(payload); q['id']=new_id
                    con.execute('UPDATE generated SET id=?,question=? WHERE id=?',(new_id,json.dumps(q),old_id))
                    con.execute('UPDATE sessions SET question_id=? WHERE question_id=?',(new_id,old_id))
                    con.execute('UPDATE attempts SET question_id=? WHERE question_id=?',(new_id,old_id))
            yield con
    finally:
        con.close()

def extras():
    with db() as c:
        return [json.loads(r[0]) for r in c.execute('SELECT question FROM generated ORDER BY id')]

def active(qid):
    with db() as c:
        row=c.execute('SELECT * FROM sessions WHERE question_id=? AND finished IS NULL ORDER BY id DESC LIMIT 1',(qid,)).fetchone()
        return dict(row) if row else None

def begin(q,mode,minutes=None):
    prior=active(q['id'])
    if prior:
        if prior['mode']!=mode:
            raise ValueError(f"An active {prior['mode']} session exists. Finish it before changing mode.")
        return prior
    now=time.time()
    deadline=now+60*(minutes if minutes is not None else q['minutes']) if mode=='interview' else None
    with db() as c:
        cur=c.execute('INSERT INTO sessions(question_id,mode,started,deadline) VALUES (?,?,?,?)',(q['id'],mode,now,deadline))
        return dict(c.execute('SELECT * FROM sessions WHERE id=?',(cur.lastrowid,)).fetchone())

def record(q,session,sql,result,submitted=None):
    now=time.time() if submitted is None else submitted
    tags=q['tags']
    # These labels are evidence-based associations, not claims about intent.
    category=result['category']
    if category=='duplicate rows':
        tags=['duplicates']
    elif category in ('column names','ordering','execution error','read-only / syntax','time limit'):
        tags=[category]
    with db() as c:
        cur=c.execute('INSERT INTO attempts(session_id,question_id,submitted,elapsed,sql,passed,category,feedback,tags) VALUES (?,?,?,?,?,?,?,?,?)',
            (session['id'],q['id'],now,max(0,now-session['started']),sql,int(result['pass_']),category,json.dumps(result),json.dumps(tags)))
        if result['pass_'] or session['mode']=='interview':
            c.execute('UPDATE sessions SET finished=?,passed=? WHERE id=?',(now,int(result['pass_']),session['id']))
        attempt_id=cur.lastrowid
    generated=generate_if_needed()
    return attempt_id,generated

def weakness_counts():
    counts=Counter()
    with db() as c:
        for row in c.execute('SELECT tags FROM attempts WHERE passed=0'):
            counts.update(json.loads(row[0]))
    return counts

def generate_if_needed(force=False):
    counts=weakness_counts()
    supported={'multi_row','age','duplicates','three_tables','joins','nulls','filtering','aggregation','having','conditional_aggregation','exists','not_exists','cte','window','dates','subqueries','string_patterns'}
    created=[]
    with db() as c:
        for tag,count in sorted(counts.items(),key=lambda x:(-x[1],x[0])):
            if tag not in supported or count<2:
                continue
            variants=c.execute('SELECT COUNT(*) FROM generated WHERE target=?',(tag,)).fetchone()[0]
            if variants>=min(count//2,6) and not force:
                continue
            qid=max(max(q['id'] for q in QUESTIONS),c.execute('SELECT COALESCE(MAX(id),0) FROM generated').fetchone()[0])+1
            q=targeted_question(qid,tag,variants)
            c.execute('INSERT INTO generated VALUES (?,?,?,?)',(qid,tag,variants,json.dumps(q)))
            created.append(qid)
            # One new targeted question per submitted attempt keeps the bank focused.
            break
    return created

def finish(qid):
    session=active(qid)
    if not session:
        raise ValueError('No active session for that question.')
    with db() as c:
        if not c.execute('SELECT 1 FROM attempts WHERE session_id=?',(session['id'],)).fetchone():
            raise ValueError('Submit an attempt before finishing. Reference solutions unlock only after an attempt.')
        c.execute('UPDATE sessions SET finished=? WHERE id=?',(time.time(),session['id']))

def review_attempt(qid):
    if active(qid):
        raise ValueError(f'Finish the active question first: python practice.py finish {qid}')
    with db() as c:
        row=c.execute('SELECT * FROM attempts WHERE question_id=? ORDER BY id DESC LIMIT 1',(qid,)).fetchone()
        if not row:
            raise ValueError('Review is locked until you submit an attempt and complete the session.')
        return dict(row)

def history(qid=None):
    with db() as c:
        return [dict(r) for r in c.execute('SELECT a.id,a.question_id,s.mode,a.submitted,a.elapsed,a.passed,a.category FROM attempts a JOIN sessions s ON s.id=a.session_id'+(' WHERE a.question_id=?' if qid else '')+' ORDER BY a.id', (qid,) if qid else ())]

def reset():
    with db() as c:
        c.executescript('DELETE FROM attempts; DELETE FROM sessions; DELETE FROM generated;')
