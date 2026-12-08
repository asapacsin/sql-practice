"""Deterministic, adversarial synthetic data. No real personal data."""
import random
from datetime import date, timedelta

REFERENCE = date(2026, 12, 7)
DDL = [
    "CREATE TABLE departments (department_id INT PRIMARY KEY, department_name VARCHAR(80) NOT NULL)",
    "CREATE TABLE employees (employee_id INT PRIMARY KEY, name VARCHAR(100) NOT NULL, birth_date DATE NULL, department_id INT NULL, FOREIGN KEY (department_id) REFERENCES departments(department_id))",
    "CREATE TABLE languages (employee_id INT NOT NULL, language VARCHAR(40) NULL, proficiency VARCHAR(30) NULL, FOREIGN KEY (employee_id) REFERENCES employees(employee_id))",
    "CREATE TABLE jobs (job_id INT PRIMARY KEY, title VARCHAR(100) NOT NULL, department_id INT, FOREIGN KEY (department_id) REFERENCES departments(department_id))",
    "CREATE TABLE applications (application_id INT PRIMARY KEY, employee_id INT NOT NULL, job_id INT NOT NULL, applied_on DATE NOT NULL, status VARCHAR(20) NOT NULL, FOREIGN KEY (employee_id) REFERENCES employees(employee_id), FOREIGN KEY (job_id) REFERENCES jobs(job_id))",
    "CREATE TABLE salary_history (employee_id INT NOT NULL, effective_date DATE NOT NULL, salary DECIMAL(10,2) NOT NULL, PRIMARY KEY (employee_id,effective_date), FOREIGN KEY (employee_id) REFERENCES employees(employee_id))",
    "CREATE TABLE customers (customer_id INT PRIMARY KEY, customer_name VARCHAR(100) NOT NULL, city VARCHAR(60) NULL)",
    "CREATE TABLE hotels (hotel_id INT PRIMARY KEY, hotel_name VARCHAR(100) NOT NULL, city VARCHAR(60) NOT NULL)",
    "CREATE TABLE bookings (booking_id INT PRIMARY KEY, customer_id INT NOT NULL, hotel_id INT NOT NULL, check_in DATE NOT NULL, check_out DATE NOT NULL, status VARCHAR(20) NOT NULL, amount DECIMAL(10,2) NULL, FOREIGN KEY (customer_id) REFERENCES customers(customer_id), FOREIGN KEY (hotel_id) REFERENCES hotels(hotel_id))",
    "CREATE TABLE masking_cases (case_id INT PRIMARY KEY, input_text VARCHAR(500) NULL)",
]
TABLES = ['departments','employees','languages','jobs','applications','salary_history','customers','hotels','bookings','masking_cases']

def masking_data(seed=0):
    r=random.Random(91573+seed)
    texts=[None,'','123456','000001','ID 123456','123456 (%d)','(%d) 123456',
           '12345','1234567','123456789012','A123456B','123456 654321','123456-654321',
           '(123456)','12 3456','12345 1234567','Keep *** and %d','ref:000000/end',
           '123456\n654321','0123456 012345','１２３４５６','١٢٣٤٥٦','密碼123456結束',
           '123456,654321,000000','already ******','123456','end 123456\n']
    if seed:
        texts.extend(['hidden '+''.join(r.choice('0123456789') for _ in range(n))+'!' for n in [5,6,7,12,6,6]])
        texts.extend([f'{r.randrange(1000000):06d} / {r.randrange(1000000):06d}',str(r.randrange(1000000)).zfill(6)+' (%d)'])
        r.shuffle(texts)
    extra=['123456(7)','000000(0)','987654(9)','123456(78)','12345(7)','1234567(8)','123456 ()','123456(٧)','123456(7)extra',' 123456','123456\n','123456(7)\n','123456(7) 654321(0)']
    return [(seed*1000+i,text) for i,text in enumerate(texts+extra,1)]

def data(seed=0):
    r = random.Random(731 + seed)
    # Hidden variants shuffle identifiers, names, departments, boundaries, and facts.
    offset = 0 if seed == 0 else seed * 1000
    dep_ids = [1,2,3,4,5,6]
    if seed:
        r.shuffle(dep_ids)
        dep_ids = [x + offset for x in dep_ids]
    deps = list(zip(dep_ids, ['IT','Human Resources','Finance','Operations','Sales','Research']))
    ids = list(range(1, 145 + seed * 5))
    if seed:
        r.shuffle(ids)
    ids = [x + offset for x in ids]
    first = ['Avery','Mei','Daniel','Priya','Sofia','Kenji','Noah','Amara','Lucas','Yuna','Elena','Omar']
    last = ['Chen','Patel','Tanaka','Martin','Kim','Garcia','Wang','Wilson','Singh','Hassan','Lin','Brown']
    employees, langs, salaries = [], [], []
    # Age boundaries, yesterday/today/tomorrow, leap day, NULL and no-department.
    births = ['2001-12-07','2001-12-08','1996-12-07','1995-12-08','1995-12-07',
              '1996-12-06','2001-12-06','1996-12-08','1998-12-07','1998-12-08',
              '1998-12-06',None,'2000-02-29','1999-03-10','1997-06-15','1999-08-20',
              '1999-01-01','1998-04-02','1997-03-03','1998-11-11']
    patterns = [
        [('English','Fluent'),('Japanese','Fluent')],
        [('English','Fluent'),('Japanese','Fluent')],
        [('English','Fluent'),('Japanese','Fluent'),('Japanese','Fluent'),('French','Basic')],
        [('English','Fluent'),('Japanese','Fluent')],
        [('English','Fluent'),('Japanese','Fluent')],
        [('English','Fluent'),('Japanese','Basic')],
        [('English','Basic'),('Japanese','Fluent')],
        [('English','Fluent')], [('Japanese','Fluent')], [],
        [('English','Fluent'),('English','Fluent')],
        [('English','Fluent'),('Japanese','Fluent')],
        [('English',None),(None,'Fluent')],
        [('English','Fluent'),('Japanese','Fluent')],
        [('English','Fluent'),('Japanese','Fluent')],
        [('English','Fluent'),('Japanese','Fluent'),('English','Basic')],
        [('Japanese','Basic'),('English','Basic')],
        [('English','Fluent'),('Japanese',None)],
        [('English','Fluent'),('Japanese','Fluent')],
        [('English','Fluent'),('Japanese','Fluent')],
    ]
    for i, eid in enumerate(ids):
        birth = births[i] if i < len(births) else date(r.randint(1975,2005), r.randint(1,12), r.randint(1,28)).isoformat()
        dep = dep_ids[0] if i < 18 else (None if i == 18 else dep_ids[1] if i == 19 else r.choice(dep_ids))
        name = f'{first[i%12]} {last[(i//12)%12]}' if not seed else f'{r.choice(first)} {r.choice(last)} {i}'
        employees.append((eid,name,birth,dep))
        language_rows = patterns[i] if i < len(patterns) else [(l,r.choice(['Basic','Intermediate','Fluent',None])) for l in r.sample(['English','Japanese','French','Mandarin','Spanish','Korean'],r.randint(0,5))]
        if seed and i >= 20 and i % 7 == 0:
            language_rows = [('English','Fluent'),('Japanese','Fluent'),('English','Fluent')]
        langs.extend((eid,*x) for x in language_rows)
        if i % 11:
            base = r.randrange(40,120,5)*1000
            salaries.extend([(eid,'2024-01-01',base),(eid,'2025-01-01',base+5000),(eid,'2026-07-01',base+10000)])
            if i % 13 == 0:
                salaries.append((eid,'2027-01-01',base+20000))
    jobs = [(offset+j, title, dep_ids[(j-1)%6]) for j,title in enumerate(['Backend Engineer','Recruiter','Accountant','Hotel Manager','Sales Lead','Research Analyst','Data Engineer','HR Analyst'],1)]
    apps=[]
    for i,eid in enumerate(ids):
        for j in range(r.randint(0,4)):
            apps.append((offset+len(apps)+1,eid,r.choice(jobs)[0],(REFERENCE-timedelta(days=r.randint(0,500))).isoformat(),r.choice(['pending','rejected','accepted'])))
    # Guaranteed repeated applications and cross-row status conditions.
    apps.extend([(offset+len(apps)+1,ids[0],jobs[0][0],'2026-12-01','rejected'),(offset+len(apps)+2,ids[0],jobs[0][0],'2026-12-02','accepted')])
    apps.append((offset+len(apps)+1,ids[0],jobs[0][0],'2026-12-02','pending'))
    customers=[(offset+i,f'{r.choice(first)} {r.choice(last)} {i}',r.choice(['Taipei','Tokyo','Osaka','Seoul',None])) for i in range(1,61)]
    hotels=[(offset+1,'Harbor Taipei','Taipei'),(offset+2,'Central Tokyo','Tokyo'),(offset+3,'Garden Osaka','Osaka'),(offset+4,'Riverside Taipei','Taipei'),(offset+5,'Seoul Studio','Seoul'),(offset+6,'Quiet Annex','Kyoto')]
    bookings=[]
    for i in range(1,221):
        ci=REFERENCE-timedelta(days=r.randint(-45,500))
        bookings.append((offset+i,r.choice(customers[:55])[0],r.choice(hotels[:5])[0],ci.isoformat(),(ci+timedelta(days=r.randint(1,7))).isoformat(),r.choice(['completed','completed','cancelled','confirmed']),None if i%23==0 else r.randrange(100,2000,50)))
    bookings.extend([
        (offset+221,offset+56,offset+1,'2026-10-01','2026-10-03','completed',300),
        (offset+222,offset+56,offset+2,'2026-11-01','2026-11-04','completed',500),
        (offset+223,offset+57,offset+1,'2026-10-01','2026-10-03','completed',300),
        (offset+224,offset+58,offset+1,'2026-10-01','2026-10-03','completed',300),
        (offset+225,offset+58,offset+2,'2026-11-01','2026-11-04','completed',500),
        (offset+226,offset+58,offset+3,'2026-12-01','2026-12-04','cancelled',100),
        (offset+227,offset+56,offset+2,'2026-11-01','2026-11-02','completed',None),
    ])
    return dict(zip(TABLES,[deps,employees,langs,jobs,apps,salaries,customers,hotels,bookings,masking_data(seed)]))

def populate(connection, schema, seed):
    with connection.cursor() as c:
        c.execute(f'CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs')
        c.execute(f'USE `{schema}`')
        for ddl in DDL:
            c.execute(ddl)
        for table,rows in data(seed).items():
            if rows:
                c.executemany(f'INSERT INTO {table} VALUES ({",".join(["%s"]*len(rows[0]))})',rows)
    connection.commit()
