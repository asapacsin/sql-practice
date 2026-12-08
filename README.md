# SQL Practice

A local SQL interview workspace with an editable browser code editor, MySQL **8.0.46**, 30 interview questions plus a digit-masking challenge, automatic judging on visible and hidden datasets, and progress tracking. Practice without AI assistance or an online account. SQL runs in MySQL; SQLite only stores learning history. The employee challenge requires age 25 or older; the masking challenge requires a CREATE FUNCTION submission.

![SQL Practice workspace showing the masking question, editable SQL code pane, and Run Code and Submit Code buttons](docs/sql-practice.png)

## Quick start

On Windows with Python 3.10+ and Git installed:

```powershell
git clone https://github.com/asapacsin/sql-practice.git
Set-Location sql-practice
powershell -NoProfile -ExecutionPolicy Bypass -File .\bootstrap.ps1
python practice.py web
```

The bootstrap creates and populates the databases, using Docker when available, reusing local MySQL where practical, or downloading a portable MySQL server. Runtime downloads, credentials, progress and dependencies are generated locally and excluded from this repository. After setup, double-click **Open SQL Practice.cmd** to reopen the editor.

The reference date is **2026-12-07**, even when your computer's date changes. MySQL comparisons are case-sensitive (`utf8mb4_0900_as_cs`). Use the exact labels in the question and schema. Ages mean completed birthdays. Unknown birth dates do not satisfy an age filter.

## Browser coding workspace

Double-click **Open SQL Practice.cmd** in this folder, or run:

```powershell
python practice.py web
```

Open [the local editor](http://127.0.0.1:8765/?question=31) in a full browser window. The question is on the left and a fully editable multiline SQL editor is on the right, with line numbers, syntax highlighting, normal selection/copy/paste/undo, Tab indentation, automatic draft saving and a draggable divider. Choose Question 1 (employees) or Question 31 (masking) from the Challenge menu. The remaining questions are available in the same menu.

**Run Code** executes against visible data and displays actual MySQL results or errors below the editor. **Submit Code** runs the existing judge on all four datasets and records the result. Schema, Sample data, History and Review tabs sit beside the problem. Failed practice attempts can be completed using **Finish & review**; reference and alternative solutions stay locked until an attempt and completed session.

Keyboard shortcuts: **Ctrl+Enter** runs, **Ctrl+Shift+Enter** submits, **Ctrl+S** saves. You can click into and modify any existing line. Reset editor restores a blank starter after confirmation. A theme toggle changes the workspace appearance.

Practice timing starts when you first edit or run a query. To take a timed interview, choose Interview and click Start session before solving. Run is disabled in interviews; failure diagnostics remain in Review after submission.

Everything is local. The server binds to `127.0.0.1`, requires same-origin requests for writes and does not send your SQL to an external service. No desktop-control permission is needed to use it. Keep the server process running while practicing. To choose another port or start without automatically opening a browser:

```powershell
python practice.py web --port 8766 --question 1 --no-browser
```

The original file-based and terminal interfaces remain available below.

## Start an initialized environment

Open PowerShell in this folder:

```powershell
python practice.py start
python practice.py status
python practice.py list
python practice.py show 1
```

The server listens only on `127.0.0.1:3307`. Starting it is idempotent. Stop it with `python practice.py stop`; your data and progress remain. After restarting Windows, run `start` again. No Windows service or system MySQL installation was created.

## Set up from the source files on another computer

Windows requires Python 3.10+ and internet only for the initial downloads. From this directory:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\bootstrap.ps1
```

The bootstrap installs three Python dependencies into `.vendor`, uses Docker when it is installed and running, otherwise looks for a local server on port 3306, and otherwise downloads the official portable MySQL archive. MySQL already on PATH can supply the server binary for a private practice instance. Portable MySQL needs the Microsoft Visual C++ runtime normally present on Windows; a missing DLL error identifies that requirement. The [official MySQL Windows installation guide](https://dev.mysql.com/doc/refman/8.0/en/windows-installation.html) describes the ZIP distribution.

Explicit choices are available:

```powershell
# Private portable instance; default port 3307
powershell -NoProfile -ExecutionPolicy Bypass -File .\bootstrap.ps1 -Backend Portable

# Docker uses mysql:8.0.46, a named volume, and a loopback-only port mapping
powershell -NoProfile -ExecutionPolicy Bypass -File .\bootstrap.ps1 -Backend Docker

# Reuse a local MySQL 8.0 instance; admin needs CREATE DATABASE/USER and GRANT
$env:MYSQL_ADMIN_PASSWORD = 'your-existing-password'
powershell -NoProfile -ExecutionPolicy Bypass -File .\bootstrap.ps1 -Backend Existing -Port 3306 -AdminUser root
Remove-Item Env:MYSQL_ADMIN_PASSWORD
```

On Linux/macOS with Python and Docker already installed:

```sh
python3 -m pip install --target .vendor -r requirements.txt
python3 practice.py setup --docker
python3 practice.py start
```

To reuse an existing MySQL server directly, set `MYSQL_ADMIN_PASSWORD` and run `python practice.py setup --existing --port 3306 --user root`. Setup checks the server version and refuses to overwrite existing schema names. MySQL 8.4 and MariaDB are not substitutes for this environment. Only a managed practice instance can be stopped by the CLI.

## Inspect schemas and sample data

```powershell
python practice.py schema
python practice.py schema employees
python practice.py sample employees --limit 10
python practice.py sample languages --limit 20
python practice.py sample applications
```

Tables and their relationship keys:

| Table | Purpose and relationships |
| --- | --- |
| departments | `department_id` primary key; department name |
| employees | `employee_id` primary key; birth date; nullable `department_id` |
| languages | many records per `employee_id`; language and proficiency can be NULL; duplicates intentional |
| jobs | `job_id` primary key; job's department |
| applications | `application_id` primary key; employee, job, applied date, status |
| salary_history | employee + effective date primary key; salary; some future rows |
| customers | customer ID, name and nullable city |
| hotels | hotel ID, name and city |
| bookings | booking ID; customer, hotel, check-in/out, status, nullable amount |
| masking_cases | case ID and nullable input text for SQL masking exercises |

The initial visible dataset has 144 employees, 6 departments, 357 language rows, 8 jobs, 264 applications, 400 salary history rows, 60 customers, 6 hotels and 227 bookings. Hidden datasets change identifiers, names, department IDs, record counts and randomized facts. Designed records cover both language requirements, only one requirement, mixed proficiency, duplicate records, no records, NULLs, birthdays today/tomorrow/yesterday, age boundaries, application date ties, salary ties, future salaries, empty hotels and cross-city customer exclusions. All data is synthetic and reproducible.

## Practice mode

Type SQL directly into the program, over as many lines as needed:

```powershell
# Employee interview question
python practice.py solve 1

# Six-digit masking question
python practice.py solve 31
```

At the `sql>` prompt, enter your own SQL. Enter `/submit` on its own line to judge it. In practice mode, `/run` executes the draft on visible data; `/clear` clears it; `/schema` shows schemas; `/schema masking_cases` shows the masking table; `/show` repeats the question; `/quit` saves your draft and leaves the session timer running. The SQL text is automatically saved in `.state/drafts/questionN.sql` and restored when you return. A PASS ends the editor; an unsuccessful practice submission lets you keep editing. Use `/clear` before entering a replacement query. Ctrl+C or end-of-input saves and exits as well. This editor and file submissions use the same evaluator and progress history.

For a timed editor, use `python practice.py solve 31 --mode interview --minutes 15`. One submission ends the interview. `/run` remains disabled during interviews.

Question 31 is a **MySQL stored-function exercise**. Submit a complete `CREATE FUNCTION mask_sensitive(p_text VARCHAR(500)) RETURNS VARCHAR(500)` definition, declared `DETERMINISTIC NO SQL`. Both `RETURN expression` and `BEGIN ... END` bodies are supported. The editor provides an unfinished function template with no reference logic. Run Code creates the function in a temporary schema and calls it on visible inputs; Submit Code repeats this on visible and hidden datasets.

Match the entire input against either six ASCII digits or six ASCII digits followed immediately by one digit in parentheses. Mask all digits in a matching identifier, including the parenthesized digit. Preserve NULL and leave nonmatching inputs unchanged.

| Input | Function result |
| --- | --- |
| `123456` | `******` |
| `123456(7)` | `******(*)` |
| `000001(0)` | `******(*)` |
| `1234567` | `1234567` |
| `123456(78)` | `123456(78)` |
| `ID 123456` | `ID 123456` |
| NULL | NULL |

Use `answers/question31.sql` for file submissions. The test harness generates `case_id, input_text, masked_text` by calling your function; those are test-result columns, not a SELECT you need to submit. The original employee question remains a SELECT exercise using `employees`, `departments` and `languages`, with **age at least 25**, IT, fluent English and fluent Japanese. There is no upper age limit.

Existing installations are upgraded automatically by `python practice.py start`; `python practice.py upgrade` explicitly adds the masking data without resetting original data or learning history. If an older generated question used number 31, it and its attempts are moved together to an unused ID.

```powershell
# Start timing when you start solving
python practice.py begin 1

# Edit answers/question1.sql in your preferred editor, then submit
python practice.py submit 1 answers/question1.sql

# Execute a read-only file on visible data without judging it
python practice.py run answers/question1.sql

# judge is an alias for submit; both run the full evaluator
python practice.py judge 1 answers/question1.sql
```

Practice mode allows unlimited attempts. Each submission reports PASS/FAIL and, on failure, the category, missing/unexpected counts, and up to three visible row examples. Hidden failures disclose the category but never hidden rows. Alternative SQL approaches are accepted by comparing results rather than query text.

`begin` preserves the original timer across commands. Submitting without `begin` starts an implicit practice session at submission time; use `begin` for meaningful completion times. A PASS completes the session. To end an unsuccessful session and unlock review:

```powershell
python practice.py finish 1
python practice.py review 1
```

## Interview mode

```powershell
python practice.py begin 1 --mode interview --minutes 15
python practice.py status
python practice.py submit 1 answers/question1.sql
python practice.py review 1
```

The timer persists between commands; `--minutes` is optional (defaults: 12/20/30 minutes by level). One submission ends the interview session. Late submissions fail the time limit and are recorded. The CLI gives PASS/FAIL at submission, withholding failure diagnostics until you explicitly review. `run` is disabled while an interview is active. Schema inspection remains available. You cannot change an active session's mode or extend its timer. An interview must be begun before submission; a submission-time timer would not measure your work.

## Review, history, weaknesses and targeted questions

```powershell
python practice.py history
python practice.py history 1
python practice.py weaknesses
python practice.py list
python practice.py generate
python practice.py review 1
```

Review requires a submitted attempt and a completed session. It shows your SQL, the verdict and diagnostics, relevant concept explanations, a reference solution, and an alternative solution. Initial questions use different SQL formulations, such as aggregation versus existence checks or ranking versus correlated subqueries. Review is deliberately unavailable before an attempt. To preserve the exercise, use the CLI rather than reading `bank.py`, the test oracle, or internal state files, which contain judge material.

History stores every submission, elapsed solving time, mode, verdict, category and SQL. Failed attempts are associated with the question's concepts; explicit duplicate/order/column/runtime failures receive narrower labels. Associations indicate what to practice, not certainty about your reasoning. Two failed attempts associated with a concept trigger a new parameterized question automatically, starting at question 32. `generate` requests another targeted variant once repeated failures exist. Variants focus on bilingual age filters, language exclusions, language counts, current salaries or digit masking. Generated questions use the same hidden-data judge.

Question 1 is the initial interview benchmark and intentionally spans several later concepts. The rest build progressively: questions 2–6 basic joins/ages, 7–12 three-table relationships, 13–18 cross-row conditions and aggregation, 19–24 subqueries/existence/CTEs, 25–30 window functions and combined business rules. Recruitment and employee scenarios come first; hotel and customer scenarios reinforce the same patterns.

## Judge contract and limits

- Output column names **and their order** must match exactly. Extra columns fail.
- Values and row multiplicities must match. An unwanted duplicate fails even if every distinct value is correct. NULL differs from empty text and zero. Numeric results compare as numbers; numeric text is not a number.
- Required sort keys are checked. Rows tied on all requested keys can appear in either order, including Question 1's age ties.
- Every submission must pass the visible dataset and all three hidden datasets. Visible-result hard-coding is tested and rejected.
- Query exercises accept exactly one SELECT, including CTEs, subqueries, unions and window functions. Question 31 instead accepts one CREATE FUNCTION definition and runs it under a limited temporary account. The SQL parser rejects mutations, locks, executable comments, hints, session variables, schema-qualified access and unapproved functions. Standard MySQL interview SQL is supported; stored routines and arbitrary plugins/UDFs are outside this exercise.
- Each execution has a 2.5-second server limit, a cancellation watchdog, a socket timeout, a 5,000-row output cap and a 100 KB SQL limit. Submissions run in read-only transactions under a SELECT-only account, with no FILE or administrative privilege. Managed MySQL also disables local file imports and server-side file export/import.
- This is a local learning environment. Hidden data and solutions are withheld through the CLI, not cryptographically concealed from the computer owner. Connection credentials are local in `.state/connection.json`; do not share or commit `.state`.

Exit codes: `0` success/PASS, `1` evaluated FAIL, `2` invalid command, unavailable database or setup error. SQL execution errors are recorded as FAIL with the MySQL error message.

## Verify the evaluator

```powershell
python practice.py test
```

All 45 automated tests passed on this installation, including 124 question/dataset comparisons with an independent Python business-rule oracle and 124 alternative-solution/dataset checks. Tests also exercise wrong ages, same-row language logic, duplicate multiplication, order/alias/value errors, hard-coding, read-only enforcement, timeouts, row limits, review locks, persistent interview timers, tracking, resets, adaptive generation, stored-function compilation, check-digit masking, function timeouts and temporary-schema cleanup, incorrect masking, interactive entry for both exercises, upgrades and stopping/restarting the private portable server. Browser API tests verify real MySQL Run/Submit behavior for both focus questions, draft persistence, schema/sample data, history, review locks and same-origin protection. Tests use temporary progress databases and preserve your attempts. JavaScript syntax was checked with Node. The Docker and existing-server setup options are supplied but were not exercised here because neither backend was installed.

## Reset practice progress

```powershell
python practice.py reset-progress --yes
```

This clears attempts, session timers and generated questions. It preserves the practice data, server and 31 built-in questions. Saved interactive SQL drafts also remain. Setup does not reset data. To recover from a partial first setup, run `python practice.py setup` again: it resumes connection/account setup and validates already-created datasets. It refuses to overwrite an incomplete or conflicting schema. For a partial schema, back up the folder and use the local administrator connection to remove **only the incomplete practice schema** before retrying; never remove an existing MySQL data directory. Server logs are in `.runtime/mysql-error.log` (portable) or `docker logs sql-interview-mysql` (Docker).

If this folder is moved, the portable MySQL paths in `.runtime/my.ini` must be updated while the server is stopped. Keep this installation at its current path for normal use. If a command is run inside a restricted agent sandbox, local socket access may require that agent's normal execution approval; commands in your own PowerShell do not use that sandbox.

## First question

Use `python practice.py show 1` for the complete prompt. Write your answer in `answers/question1.sql`. The starter file contains no solution or hint.

## Completed attempts

The `solutions/` directory contains corrected submissions saved after attempts. Open these only when reviewing completed exercises:

- [Question 1: bilingual IT employees](solutions/question1.sql): links each language row to the employee, calculates exact age on the fixed reference date, and sorts by age descending.
- [Question 31: masking function](solutions/question31.sql): checks exact input length so a trailing newline does not match an identifier format.

Both saved submissions pass the visible dataset and all three hidden datasets. The browser and `answers/` starter templates remain available for fresh practice.
