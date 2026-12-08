#!/usr/bin/env python3
"""Minimal MySQL interview practice CLI. Run --help for commands."""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from engine import ROOT,config,connect,execute,judge
from dataset import TABLES,REFERENCE
from bank import QUESTIONS,get_question,alternative
import progress
import runtime

def output_table(columns,rows):
    values=[[('NULL' if v is None else str(v)) for v in row] for row in rows]
    widths=[min(65,max([len(str(c))]+[len(row[i]) for row in values])) for i,c in enumerate(columns)]
    print(' | '.join(str(c).ljust(w) for c,w in zip(columns,widths)))
    print('-+-'.join('-'*w for w in widths))
    for row in values:
        print(' | '.join(v[:w].ljust(w) for v,w in zip(row,widths)))
    print(f'{len(rows)} row(s)')

def show(q):
    print(f"Question {q['id']} — Level {q['level']}: {q['title']}")
    print(f'Reference date: {REFERENCE}. Default interview limit: {q["minutes"]} minutes.')
    print(q['task'])
    print('Required columns: '+', '.join(q['columns']))
    print('Schemas: python practice.py schema | Samples: python practice.py sample employees')

def sql_file(path):
    text=Path(path).read_text(encoding='utf-8-sig')
    if not text.strip():
        raise ValueError('The SQL file is empty.')
    return text

def solve(q,mode='practice',minutes=None):
    """A multiline SQL prompt using exactly the same judge as file submissions."""
    if minutes is not None and minutes<=0:
        raise ValueError('Minutes must be positive.')
    session=progress.begin(q,mode,minutes)
    show(q)
    print(f"{session['mode'].title()} session. Type SQL over multiple lines, then /submit on its own line.")
    print('Commands: /submit, /run (visible data), /clear, /show, /schema [table], /quit.')
    print('Drafts are saved automatically. /quit leaves the session timer running.')
    draft=ROOT/'.state'/'drafts'/f'question{q["id"]}.sql'
    draft.parent.mkdir(parents=True,exist_ok=True)
    lines=draft.read_text(encoding='utf-8').splitlines() if draft.exists() else []
    if lines:
        print('Restored draft:\n'+'\n'.join(lines))
    while True:
        try:
            line=input('sql> ' if not lines else '...> ')
        except (EOFError,KeyboardInterrupt):
            print('\nDraft saved. Session timer continues.'); return 0
        command=line.strip()
        if command=='/quit':
            print(f'Draft saved. Resume with: python practice.py solve {q["id"]} --mode {mode}')
            return 0
        if command=='/clear':
            lines=[]; draft.write_text('',encoding='utf-8'); print('Draft cleared.'); continue
        if command=='/show':
            show(q); continue
        if command.startswith('/schema'):
            parts=command.split()
            if len(parts)>2 or (len(parts)==2 and parts[1] not in TABLES):
                print('Use /schema or /schema followed by a practice table name.'); continue
            try:
                main(['schema']+parts[1:])
            except Exception as exc:
                print('ERROR: '+str(exc))
            continue
        if command in ('/submit','/run'):
            if not lines or not '\n'.join(lines).strip():
                print('Enter SQL first.'); continue
            try:
                if command=='/run' and q.get('kind')=='function':
                    from function_judge import execute_function
                    output_table(*execute_function(sql_file(draft),config()['schemas'][0]));result=0
                else:
                    result=main(['submit',str(q['id']),str(draft)] if command=='/submit' else ['run',str(draft)])
            except Exception as exc:
                print('ERROR: '+str(exc)); continue
            if command=='/submit' and (result==0 or mode=='interview'):
                return result
            continue
        if command.startswith('/'):
            print('Unknown command. Use /submit, /run, /clear, /show, /schema, or /quit.'); continue
        lines.append(line)
        draft.write_text('\n'.join(lines)+'\n',encoding='utf-8')

REVIEW_NOTES={
    'multi_row':'Language requirements can be satisfied by different records belonging to the same employee. Test each condition independently before deciding whether the employee qualifies.',
    'age':'Exact age counts completed birthdays. Use the fixed reference date and inspect birthdays today, tomorrow, and yesterday, including ages 24/25 and 30/31.',
    'duplicates':'Joining a one-to-many table can multiply employees. Check the output grain and whether identical records should affect counts.',
    'three_tables':'Follow foreign keys and decide which entity each output row represents. Filters in a LEFT JOIN ON clause preserve unmatched parent rows.',
    'joins':'Check join keys and whether unmatched parents should be retained.',
    'nulls':'NULL is unknown: comparisons with it are not true. COUNT(column) excludes NULL; COUNT(*) includes rows.',
    'aggregation':'Group at the requested business entity grain before combining counts from independent one-to-many relationships.',
    'having':'WHERE filters input records; HAVING filters grouped results. Distinct counts can avoid duplicate-driven overcounting.',
    'conditional_aggregation':'Aggregate separate conditions independently. CASE expressions can represent counts or existence flags for each requirement.',
    'exists':'EXISTS tests whether at least one qualifying related record exists without multiplying the parent.',
    'not_exists':'NOT EXISTS excludes a parent if any disqualifying record exists. Include NULL explicitly when NULL is disqualifying.',
    'cte':'Use CTEs to establish one clear grain per intermediate result and avoid multiplying independent histories.',
    'window':'Define PARTITION BY, ordering, tie breakers, and the window frame deliberately. ROW_NUMBER chooses one record; DENSE_RANK preserves salary or age ties.',
    'dates':'Check reference-date eligibility and whether date subtraction means days or completed years.',
    'subqueries':'Correlate every required entity key. For repeated applications, both employee and job must match.',
    'string_patterns':'Check digit-run boundaries, ASCII versus Unicode digits, multiple occurrences, leading zeroes, NULLs and empty strings. Preserve everything outside the matched run.',
}

def main(argv=None):
    parser=argparse.ArgumentParser(description='Local MySQL 8.0 SQL interview practice. No hints or solutions before an attempt.')
    sub=parser.add_subparsers(dest='command',required=True)
    p=sub.add_parser('setup',help='Initialize the visible and hidden databases once')
    p.add_argument('--existing',action='store_true'); p.add_argument('--docker',action='store_true')
    p.add_argument('--host',default='127.0.0.1'); p.add_argument('--port',type=int,default=3307); p.add_argument('--user',default='root')
    for name in ('start','stop','status','list','weaknesses','generate','test','upgrade'):
        sub.add_parser(name)
    for name in ('show','finish','review'):
        p=sub.add_parser(name); p.add_argument('question',type=int)
    p=sub.add_parser('begin'); p.add_argument('question',type=int); p.add_argument('--mode',choices=['practice','interview'],default='practice'); p.add_argument('--minutes',type=float)
    p=sub.add_parser('solve',help='Type and submit SQL in an interactive multiline prompt'); p.add_argument('question',type=int); p.add_argument('--mode',choices=['practice','interview'],default='practice'); p.add_argument('--minutes',type=float)
    p=sub.add_parser('web',help='Open the browser SQL editor with Run and Submit'); p.add_argument('--port',type=int,default=8765); p.add_argument('--question',type=int,default=31); p.add_argument('--no-browser',action='store_true')
    p=sub.add_parser('submit',aliases=['judge']); p.add_argument('question',type=int); p.add_argument('file'); p.add_argument('--mode',choices=['practice','interview']); p.add_argument('--minutes',type=float)
    p=sub.add_parser('run',help='Execute a read-only SQL file on visible data without judging'); p.add_argument('file')
    p=sub.add_parser('schema'); p.add_argument('table',nargs='?',choices=TABLES)
    p=sub.add_parser('sample'); p.add_argument('table',choices=TABLES); p.add_argument('--limit',type=int,default=5)
    p=sub.add_parser('history'); p.add_argument('question',type=int,nargs='?')
    p=sub.add_parser('reset-progress'); p.add_argument('--yes',action='store_true')
    args=parser.parse_args(argv)
    cmd=args.command
    if cmd=='setup':
        if args.existing and args.docker:
            raise ValueError('Choose either --existing or --docker.')
        cfg=runtime.setup(args.existing,args.host,args.port,args.user,args.docker)
        print(f"Initialized MySQL {cfg['version']} at {cfg['host']}:{cfg['port']}. Visible database: sql_practice; 3 hidden datasets.")
    elif cmd=='start':
        cfg=runtime.start(); runtime.upgrade(); print(f"MySQL ready at {cfg['host']}:{cfg['port']}.")
    elif cmd=='upgrade':
        runtime.start(); count=runtime.upgrade(); print(f'Exercise datasets ready. Added masking_cases to {count} database(s); existing data and history preserved.')
    elif cmd=='stop':
        runtime.stop(); print('Practice MySQL stopped. Data and history are preserved.')
    elif cmd=='list':
        for q in QUESTIONS+progress.extras():
            print(f"{q['id']:2d}  Level {q['level']}  {q['title']}")
    elif cmd=='solve':
        return solve(get_question(args.question,progress.extras()),args.mode,args.minutes)
    elif cmd=='web':
        from webapp import serve
        runtime.start(); runtime.upgrade(); serve(args.port,not args.no_browser,args.question)
    elif cmd in ('show','begin'):
        q=get_question(args.question,progress.extras())
        if cmd=='begin':
            if args.minutes is not None and args.minutes<=0:
                raise ValueError('Minutes must be positive.')
            session=progress.begin(q,args.mode,args.minutes)
            print(f"{session['mode'].title()} session started. Timer persists across CLI commands.")
            if session['deadline']:
                print(f"Time remaining: {max(0,session['deadline']-time.time()):.0f} seconds. Interview ends after one submission.")
        show(q)
    elif cmd in ('submit','judge'):
        q=get_question(args.question,progress.extras()); sql=sql_file(args.file)
        session=progress.active(q['id'])
        if session and args.mode and session['mode']!=args.mode:
            raise ValueError('Cannot switch mode during an active session. Finish it first.')
        if not session:
            if args.mode=='interview':
                raise ValueError(f'Begin the timer first: python practice.py begin {q["id"]} --mode interview')
            if args.minutes is not None and args.minutes<=0:
                raise ValueError('Minutes must be positive.')
            session=progress.begin(q,args.mode or 'practice',args.minutes)
        submitted=time.time()
        if session['deadline'] and submitted>session['deadline']:
            result=dict(pass_=False,category='time limit',message='Interview time limit exceeded; query was not evaluated.',case='timer')
        else:
            result=judge(q,sql)
        aid,generated=progress.record(q,session,sql,result,submitted)
        print(f"{'PASS' if result['pass_'] else 'FAIL'} — attempt {aid}; elapsed {submitted-session['started']:.1f}s")
        if session['mode']=='practice' or result['pass_']:
            print(f"{result['category']} ({result['case']}): {result['message']}")
            for field in ('missing','unexpected'):
                if result.get(field):
                    print(f'{field.title()} row examples: '+json.dumps(result[field],ensure_ascii=False))
        else:
            print(f"Interview completed. Feedback is available in: python practice.py review {q['id']}")
        if generated:
            print('New targeted question(s): '+', '.join(map(str,generated)))
        return 0 if result['pass_'] else 1
    elif cmd=='run':
        with progress.db() as c:
            if c.execute("SELECT 1 FROM sessions WHERE mode='interview' AND finished IS NULL").fetchone():
                raise ValueError('An interview is active. Submit your answer before using run.')
        columns,rows=execute(sql_file(args.file),config()['schemas'][0]); output_table(columns,rows)
    elif cmd=='schema':
        with connect(schema=config()['schemas'][0]) as con,con.cursor() as c:
            for table in ([args.table] if args.table else TABLES):
                c.execute(f'SHOW CREATE TABLE `{table}`'); print(c.fetchone()[1]+';\n')
        print('Known business statuses: applications = pending/rejected/accepted; bookings = completed/cancelled/confirmed.')
        print('Proficiency: Basic/Intermediate/Fluent/NULL. Language records deliberately have no unique key.')
    elif cmd=='sample':
        if not 1<=args.limit<=100:
            raise ValueError('Sample limit must be 1–100.')
        # Order by all columns so repeated samples are reproducible, including languages.
        with connect(schema=config()['schemas'][0]) as con,con.cursor() as c:
            c.execute(f'SHOW COLUMNS FROM `{args.table}`'); cols=[r[0] for r in c.fetchall()]
        columns,rows=execute(f'SELECT * FROM `{args.table}` ORDER BY '+','.join(f'`{c}`' for c in cols)+f' LIMIT {args.limit}',config()['schemas'][0]); output_table(columns,rows)
    elif cmd=='finish':
        progress.finish(args.question); print('Session completed. Review is now available.')
    elif cmd=='review':
        q=get_question(args.question,progress.extras()); attempt=progress.review_attempt(q['id']); feedback=json.loads(attempt['feedback'])
        print(f"Question {q['id']}; latest attempt {attempt['id']}: {'PASS' if attempt['passed'] else 'FAIL'}")
        print(json.dumps(feedback,indent=2,ensure_ascii=False))
        print('\nYour submission:\n'+attempt['sql'])
        if not attempt['passed'] and feedback['category']=='ordering':
            print('Your row multiset was correct. Apply the question’s required ordering, including secondary keys.')
        elif not attempt['passed'] and feedback['category']=='column names':
            print('Match the output aliases and column order exactly; values alone do not satisfy the output contract.')
        elif not attempt['passed']:
            print('Use the reported row differences and the checks below to isolate the failed condition. Concept labels describe the question, and do not prove a particular cause.')
        for tag in q['tags']:
            if tag in REVIEW_NOTES:
                print('- '+REVIEW_NOTES[tag])
        print('\nReference solution (unlocked after completion):\n'+q.get('solution',q['sql'])+';')
        print('\nAlternative solution:\n'+alternative(q)+';')
        if q['id']>max(item['id'] for item in QUESTIONS):
            print('This alternative composes the result as a derived table and reapplies the output order. Compare its execution shape with the reference; it is a composition alternative, not a different algorithm.')
    elif cmd=='history':
        rows=progress.history(args.question)
        output_table(['attempt','question','mode','submitted (local)','seconds','result','category'],[(r['id'],r['question_id'],r['mode'],datetime.fromtimestamp(r['submitted']).strftime('%Y-%m-%d %H:%M:%S'),round(r['elapsed'],1),'PASS' if r['passed'] else 'FAIL',r['category']) for r in rows])
    elif cmd=='weaknesses':
        counts=progress.weakness_counts()
        print('Failed-attempt associations (a wrong answer can involve several concepts):')
        output_table(['concept','failed attempts'],counts.most_common())
    elif cmd=='generate':
        generated=progress.generate_if_needed(force=True)
        print('Generated targeted question(s): '+','.join(map(str,generated)) if generated else 'No repeated concept failures yet. Questions are generated automatically after repeated failures.')
    elif cmd=='reset-progress':
        if not args.yes:
            raise ValueError('This deletes attempts, sessions and generated questions. Run reset-progress --yes to confirm.')
        progress.reset(); print('Practice progress reset. Database contents preserved.')
    elif cmd=='status':
        cfg=config()
        with connect(schema=cfg['schemas'][0]) as con,con.cursor() as c:
            c.execute('SELECT VERSION()'); print('MySQL '+c.fetchone()[0])
            for table in TABLES:
                c.execute(f'SELECT COUNT(*) FROM `{table}`'); print(f'{table}: {c.fetchone()[0]} rows')
        with progress.db() as c:
            print('Active sessions:')
            for s in c.execute('SELECT * FROM sessions WHERE finished IS NULL'):
                print(f"Question {s['question_id']}: {s['mode']}; {time.time()-s['started']:.0f}s elapsed"+(f"; {max(0,s['deadline']-time.time()):.0f}s remaining" if s['deadline'] else ''))
    elif cmd=='test':
        import unittest
        suite=unittest.defaultTestLoader.discover(str(ROOT/'tests'))
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1
    return 0

if __name__=='__main__':
    # Keep redirected CLI output readable on Windows as well as UTF-8 terminals.
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    try:
        raise SystemExit(main())
    except (ValueError,OSError,KeyError) as exc:
        print('ERROR: '+str(exc),file=sys.stderr); raise SystemExit(2)
    except Exception as exc:
        # Database availability and MySQL error messages remain visible without a traceback.
        print(f'ERROR ({type(exc).__name__}): {exc}',file=sys.stderr); raise SystemExit(2)
