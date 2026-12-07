'use strict';
const $ = id => document.getElementById(id);
const editor = $('sql-editor');
const state = {q:null,tab:'problem',session:null,busy:false,saveTimer:null,savePromise:null,beginPromise:null};
const escapeHtml = value => String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const code = value => `<code>${escapeHtml(value)}</code>`;
const starter = '-- Write your SQL here.\n\n';

async function api(path,body) {
  const options = body===undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json','X-Practice-Token':document.querySelector('meta[name="practice-token"]').content},body:JSON.stringify(body)};
  const response=await fetch(path,options);
  const result=await response.json();
  if(!response.ok) throw new Error(result.error || `Request failed (${response.status})`);
  return result;
}
function notify(message) {
  $('toast').textContent=message; $('toast').classList.remove('hidden');
  clearTimeout(notify.timer); notify.timer=setTimeout(()=>$('toast').classList.add('hidden'),3500);
}
function prettySeconds(seconds) {
  seconds=Math.max(0,Math.floor(seconds));
  return `${String(Math.floor(seconds/60)).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')}`;
}
function syncSession(session) {
  state.session=session;
  if(session) $('mode').value=session.mode;
  $('mode').disabled=Boolean(session);
  $('start-session').disabled=Boolean(session);
  $('start-session').textContent=session?'Session active':'Start session';
  $('run').disabled=state.busy || Boolean(session && session.mode==='interview');
  updateTimer();
}
function updateTimer() {
  const session=state.session;
  if(!session){$('timer').textContent='Not started';$('timer').classList.remove('expired');return;}
  const now=Date.now()/1000;
  $('timer').textContent=session.deadline ? `${prettySeconds(session.deadline-now)} remaining` : `${prettySeconds(now-session.started)} elapsed`;
  $('timer').classList.toggle('expired',Boolean(session.deadline && now>session.deadline));
}
setInterval(updateTimer,1000);

function highlightSql(text) {
  const pattern=/(--[^\n]*|\/\*[\s\S]*?\*\/|'(?:''|\\.|[^'\\])*'|"(?:""|\\.|[^"\\])*"|`(?:``|[^`])*`|\b(?:SELECT|FROM|WHERE|JOIN|LEFT|RIGHT|INNER|OUTER|CROSS|ON|AS|AND|OR|NOT|NULL|IS|IN|EXISTS|BETWEEN|DISTINCT|GROUP|BY|HAVING|ORDER|ASC|DESC|WITH|RECURSIVE|UNION|ALL|CASE|WHEN|THEN|ELSE|END|OVER|PARTITION|ROWS|RANGE|CURRENT|ROW|PRECEDING|FOLLOWING|UNBOUNDED|LIMIT|OFFSET|TRUE|FALSE|LIKE|REGEXP|INTERVAL)\b|\b\d+(?:\.\d+)?\b)/gi;
  let output='',last=0;
  for(const match of text.matchAll(pattern)) {
    output+=escapeHtml(text.slice(last,match.index));
    const token=match[0];
    const kind=token.startsWith('--')||token.startsWith('/*')?'comment':/^["'`]/.test(token)?'string':/^\d/.test(token)?'number':'keyword';
    output+=`<span class="token-${kind}">${escapeHtml(token)}</span>`;
    last=match.index+token.length;
  }
  return output+escapeHtml(text.slice(last))+'\n';
}
function refreshEditor() {
  $('highlight-code').innerHTML=highlightSql(editor.value);
  const count=editor.value.split('\n').length;
  $('line-numbers').textContent=Array.from({length:count},(_,i)=>i+1).join('\n');
  $('line-count').textContent=`${count} ${count===1?'line':'lines'}`;
  updateCursor(); syncScroll();
}
function syncScroll() {
  $('highlight').scrollTop=editor.scrollTop;
  $('highlight').scrollLeft=editor.scrollLeft;
  $('line-numbers').scrollTop=editor.scrollTop;
}
function updateCursor() {
  const before=editor.value.slice(0,editor.selectionStart).split('\n');
  $('cursor-position').textContent=`Ln ${before.length}, Col ${before.at(-1).length+1}`;
}
async function saveDraft() {
  clearTimeout(state.saveTimer);
  if(!state.q) return;
  const id=state.q.id,sql=editor.value;
  $('save-status').textContent='Saving…';
  const promise=api('/api/draft',{question:id,sql});
  state.savePromise=promise;
  try {await promise;if(state.q.id===id)$('save-status').textContent='Draft saved locally';}
  catch(error){$('save-status').textContent='Save failed';notify(error.message);throw error;}
  finally{if(state.savePromise===promise)state.savePromise=null;}
}
async function ensureSession() {
  if(state.session) return state.session;
  if(state.beginPromise) return state.beginPromise;
  const id=state.q.id;
  state.beginPromise=api('/api/begin',{question:id,mode:$('mode').value}).then(result=>{if(state.q.id===id)syncSession(result.session);return result.session;}).finally(()=>state.beginPromise=null);
  return state.beginPromise;
}
editor.addEventListener('input',()=>{
  refreshEditor();$('save-status').textContent='Unsaved changes';
  clearTimeout(state.saveTimer);state.saveTimer=setTimeout(()=>saveDraft().catch(()=>{}),500);
  if(!state.session && $('mode').value==='practice')ensureSession().catch(error=>notify(error.message));
});
editor.addEventListener('scroll',syncScroll);
for(const event of ['click','keyup','select'])editor.addEventListener(event,updateCursor);
editor.addEventListener('keydown',event=>{
  if(event.key==='Tab') {
    event.preventDefault();
    const start=editor.selectionStart,end=editor.selectionEnd;
    if(start===end && !event.shiftKey){document.execCommand('insertText',false,'    ');return;}
    const lineStart=editor.value.lastIndexOf('\n',Math.max(0,start-1))+1;
    const text=editor.value.slice(lineStart,end);
    const changed=event.shiftKey?text.replace(/^ {1,4}/gm,''):text.replace(/^/gm,'    ');
    editor.setSelectionRange(lineStart,end);document.execCommand('insertText',false,changed);
    editor.setSelectionRange(lineStart,lineStart+changed.length);
  }
  if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();perform(event.shiftKey?'submit':'run');}
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='s'){event.preventDefault();saveDraft().then(()=>notify('Draft saved')).catch(()=>{});}
});

function tableHtml(columns,rows,limit=200) {
  if(!rows.length)return '<p class="muted">No rows returned.</p>';
  return `<div class="data-table-wrap"><table class="data-table"><thead><tr>${columns.map(c=>`<th>${escapeHtml(c)}</th>`).join('')}</tr></thead><tbody>${rows.slice(0,limit).map(row=>`<tr>${row.map(value=>value===null?'<td class="null">NULL</td>':`<td>${escapeHtml(value)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`+(rows.length>limit?`<p class="sample-label">Showing the first ${limit} of ${rows.length} rows.</p>`:'');
}
function problemHtml(q) {
  let task='';
  if(q.id===1) {
    task=`<h2>Objective</h2><p>Your recruitment team needs a shortlist of bilingual IT employees. Write <strong>one SQL query</strong> that meets every requirement.</p><h2>Requirements</h2><ol><li>Work in the <strong>IT</strong> department.</li><li>Are between <strong>25 and 30 years old, inclusive</strong>, on <strong>2026-12-07</strong>.</li><li>Have an <strong>English / Fluent</strong> language record.</li><li>Have a <strong>Japanese / Fluent</strong> language record.</li><li>May speak additional languages.</li><li>Each qualifying employee appears <strong>once</strong>, even if language records are duplicated.</li></ol><h2>Ordering</h2><p>Sort by age descending. Employees with equal ages may appear in either order.</p>`;
  } else if(q.id===31) {
    task=`<h2>Objective</h2><p>Mask six-digit codes in customer-facing text. Write <strong>one SQL query</strong> over ${code('masking_cases')} that transforms each ${code('input_text')} into ${code('masked_text')}.</p><h2>Requirements</h2><ol><li>Replace <strong>every run of exactly six ASCII digits</strong> (${code('0–9')}) with ${code('******')}.</li><li>A matching run can appear anywhere, including next to letters or punctuation.</li><li>Do not mask any part of a run containing <strong>seven or more digits</strong>.</li><li>Preserve all surrounding text, spaces, punctuation and line breaks.</li><li>Preserve NULL and empty strings. Keep one row per ${code('case_id')}, including duplicate input texts.</li><li>Leading zeroes count as digits. Non-ASCII digits remain unchanged.</li></ol><h2>Examples</h2>${tableHtml(['input_text','masked_text'],[['123456','******'],['ID 123456','ID ******'],['1234567','1234567'],['A123456B','A******B'],['123456-654321','******-******'],['123456 (%d)','****** (%d)'],[null,null]])}<p class="sample-label">${code('%d')} means a numeric pattern in the discussion; it is not a required suffix.</p><h2>Ordering</h2><p>Order by ${code('case_id')} ascending.</p>`;
  } else task=`<h2>Task</h2><p>${escapeHtml(q.task)}</p>`;
  return `<p class="eyebrow">CHALLENGE ${q.id}</p><h1>${escapeHtml(q.title)}</h1><div class="problem-meta"><span class="difficulty">Level ${q.level}</span><span>SQL · MySQL 8.0</span><span>${q.minutes} min interview</span></div>${task}<h2>Required output</h2><div class="columns-box">${q.columns.map(code).join(' ')}</div><p class="note">Write a single read-only query. Run Code checks visible data. Submit Code evaluates your answer against the visible dataset and three hidden datasets. Solutions unlock after an attempt and a completed session.</p>`;
}
async function renderTab(tab) {
  state.tab=tab;
  document.querySelectorAll('[data-tab]').forEach(button=>button.classList.toggle('active',button.dataset.tab===tab));
  const content=$('problem-content'),id=state.q.id;
  if(tab==='problem'){content.innerHTML=problemHtml(state.q);return;}
  content.innerHTML='<p class="loading">Loading…</p>';
  try {
    if(tab==='schema') {
      const schemas=await api(`/api/schema?question=${id}`);
      if(state.q.id!==id||state.tab!==tab)return;
      content.innerHTML='<p class="eyebrow">DATABASE</p><h1>Table schemas</h1><p>Use these table and column names in your query.</p>'+schemas.map(table=>`<section class="schema-card"><h2>${escapeHtml(table.name)}<span>${table.columns.length} columns</span></h2>${tableHtml(['Column','Type','Nullable','Key'],table.columns.map(c=>[c.name,c.type,c.nullable?'YES':'NO',c.key||'—']))}</section>`).join('');
    } else if(tab==='samples') {
      content.innerHTML='<p class="eyebrow">VISIBLE DATA</p><h1>Sample rows</h1><p>Hidden test data is separate from these examples.</p><select class="table-selector" id="sample-table" aria-label="Sample table">'+state.q.tables.map(table=>`<option>${escapeHtml(table)}</option>`).join('')+'</select><div id="sample-rows"></div>';
      $('sample-table').onchange=loadSample;await loadSample();
    } else if(tab==='history') {
      const history=await api(`/api/history?question=${id}`);
      if(state.q.id!==id||state.tab!==tab)return;
      content.innerHTML='<p class="eyebrow">YOUR PROGRESS</p><h1>Submission history</h1><p>Solving time is measured from the start of each session.</p>'+tableHtml(['Attempt','Result','Mode','Time','Submitted'],history.map(a=>[a.id,a.passed?'PASS':'FAIL',a.mode,prettySeconds(a.elapsed),new Date(a.submitted*1000).toLocaleString()]));
    } else if(tab==='review') {
      const result=await api(`/api/review?question=${id}`);
      if(state.q.id!==id||state.tab!==tab)return;
      content.innerHTML=`<p class="eyebrow">AFTER YOUR ATTEMPT</p><h1>Review</h1><p>Attempt ${result.attempt_id} · <strong>${result.passed?'PASS':'FAIL'}</strong></p><p>${escapeHtml(result.feedback.message)}</p><h2>Your submission</h2><pre class="review-sql">${escapeHtml(result.sql)}</pre><h2>What to check</h2><ul>${result.notes.map(note=>`<li>${escapeHtml(note)}</li>`).join('')}</ul><h2>Reference solution</h2><pre class="review-sql">${escapeHtml(result.reference)}</pre><h2>Alternative solution</h2><pre class="review-sql">${escapeHtml(result.alternative)}</pre>`;
    }
  } catch(error) {
    if(state.q.id!==id||state.tab!==tab)return;
    content.innerHTML=`<p class="eyebrow">${tab==='review'?'REVIEW LOCKED':'UNAVAILABLE'}</p><h1>${tab==='review'?'Try the question first':'Could not load this tab'}</h1><p>${escapeHtml(error.message)}</p>`;
  }
}
async function loadSample() {
  const target=$('sample-rows');if(!target)return;
  target.innerHTML='<p class="loading">Loading rows…</p>';
  try {const result=await api(`/api/sample?question=${state.q.id}&table=${encodeURIComponent($('sample-table').value)}`);target.innerHTML=tableHtml(result.columns,result.rows)+`<p class="sample-label">${result.rows.length} visible rows · NULL is shown explicitly.</p>`;}
  catch(error){target.textContent=error.message;}
}
async function loadQuestion(id) {
  if(state.q)await saveDraft();
  if(state.beginPromise)await state.beginPromise;
  const q=await api(`/api/question?question=${id}`);
  state.q=q;state.busy=false;
  $('question-select').value=String(id);
  $('file-name').textContent=`question${id}.sql`;
  editor.value=q.draft||starter;editor.scrollTop=0;editor.scrollLeft=0;
  $('save-status').textContent='Draft saved locally';refreshEditor();syncSession(q.session);
  $('results').innerHTML='<div class="empty-results"><span class="empty-icon">⌘</span><strong>Your results appear here</strong><p>Edit your SQL above. Run checks visible data;<br>Submit checks every test dataset.</p></div>';
  $('result-status').textContent='Ready';$('result-status').className='result-label';$('finish-review').classList.add('hidden');
  await renderTab('problem');history.replaceState(null,'',`/?question=${id}`);
  document.title=`Q${id} · ${q.title} — SQL Practice`;
}
async function perform(action) {
  if(state.busy||!state.q)return;
  state.busy=true;$('run').disabled=true;$('submit').disabled=true;$('question-select').disabled=true;
  $('result-status').textContent=action==='run'?'Running…':'Judging all datasets…';$('result-status').className='result-label';
  $('results').innerHTML='<p class="loading">'+(action==='run'?'Executing your SQL on visible data…':'Checking your answer on visible and hidden test datasets…')+'</p>';
  try {
    if(action==='run' && $('mode').value==='interview')throw new Error('Run is unavailable during an interview. Submit when ready.');
    if(action==='submit' && $('mode').value==='interview' && !state.session)throw new Error('Click Start session before your interview submission.');
    if($('mode').value==='practice')await ensureSession();
    await saveDraft();
    const result=await api(`/api/${action}`,{question:state.q.id,sql:editor.value,mode:$('mode').value});
    if(action==='run') {
      $('result-status').textContent='Executed';
      $('results').innerHTML=`<div class="result-summary"><span>${result.rows.length} rows</span><span>${result.execution_ms} ms</span><span>Visible dataset only</span></div>${tableHtml(result.columns,result.rows)}`;
    } else {
      syncSession(result.session);
      $('result-status').textContent=result.passed?'PASS':'FAIL';$('result-status').className=`result-label ${result.passed?'pass':'fail'}`;
      const feedback=result.feedback;
      let html=`<div class="result-summary"><span>Attempt ${result.attempt_id}</span><span>${prettySeconds(result.elapsed)} solving time</span><span>${escapeHtml(result.mode)} mode</span></div>`;
      if(result.passed)html+=`<div class="success-box"><strong>All test datasets passed.</strong><br>${escapeHtml(feedback.message)}</div>`;
      else if(feedback) {
        html+=`<p class="result-message"><strong>${escapeHtml(feedback.category)}</strong> · ${escapeHtml(feedback.case)}<br>${escapeHtml(feedback.message)}</p>`;
        for(const key of ['missing','unexpected'])if(feedback[key]?.length)html+=`<p class="sample-label">${key==='missing'?'Missing':'Unexpected'} row examples</p>${tableHtml(state.q.columns,feedback[key])}`;
      } else html+=`<p>${escapeHtml(result.message)}</p>`;
      if(result.generated?.length)html+=`<p class="sample-label">New targeted practice: question ${result.generated.join(', ')}.</p>`;
      $('results').innerHTML=html;
      $('finish-review').classList.remove('hidden');$('finish-review').textContent=result.session?'Finish & review':'Open review';
      if(result.generated?.length)await populateQuestions();
    }
  } catch(error) {
    $('result-status').textContent='Error';$('result-status').className='result-label fail';
    $('results').innerHTML=`<div class="error-box">${escapeHtml(error.message)}</div>`;
  } finally {
    state.busy=false;$('submit').disabled=false;$('question-select').disabled=false;
    $('run').disabled=Boolean(state.session&&state.session.mode==='interview');
  }
}
async function populateQuestions() {
  const list=await api('/api/questions');
  const option=q=>`<option value="${q.id}">${q.id}. ${escapeHtml(q.title)}</option>`;
  $('question-select').innerHTML='<optgroup label="Your interview focus">'+list.filter(q=>[1,31].includes(q.id)).map(option).join('')+'</optgroup><optgroup label="Question bank">'+list.filter(q=>![1,31].includes(q.id)).map(option).join('')+'</optgroup>';
  if(state.q)$('question-select').value=String(state.q.id);
}
document.querySelectorAll('[data-tab]').forEach(button=>button.onclick=()=>renderTab(button.dataset.tab));
$('question-select').onchange=()=>loadQuestion(Number($('question-select').value)).catch(error=>notify(error.message));
$('run').onclick=()=>perform('run');$('submit').onclick=()=>perform('submit');
$('start-session').onclick=()=>ensureSession().then(()=>notify('Session started')).catch(error=>notify(error.message));
$('finish-review').onclick=async()=>{
  try {if(state.session){await api('/api/finish',{question:state.q.id});syncSession(null);}await renderTab('review');}
  catch(error){notify(error.message);}
};
$('reset-editor').onclick=()=>{
  if(!window.confirm('Replace this SQL draft with a blank starter?'))return;
  editor.focus();editor.select();document.execCommand('insertText',false,starter);refreshEditor();saveDraft().catch(()=>{});
};
$('theme').onclick=()=>{document.body.classList.toggle('dark');localStorage.setItem('sql-practice-theme',document.body.classList.contains('dark')?'dark':'light');$('theme').textContent=document.body.classList.contains('dark')?'Light theme':'Dark theme';};
if(localStorage.getItem('sql-practice-theme')==='dark'){$('theme').click();}
const splitter=$('splitter');
splitter.addEventListener('pointerdown',event=>{splitter.setPointerCapture(event.pointerId);splitter.dragging=true;});
splitter.addEventListener('pointermove',event=>{if(!splitter.dragging)return;const box=$('workspace').getBoundingClientRect();const percent=Math.max(28,Math.min(65,100*(event.clientX-box.left)/box.width));document.documentElement.style.setProperty('--left-width',`${percent}%`);});
splitter.addEventListener('pointerup',()=>splitter.dragging=false);
splitter.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight'].includes(event.key))return;event.preventDefault();const current=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--left-width'));document.documentElement.style.setProperty('--left-width',`${Math.max(28,Math.min(65,current+(event.key==='ArrowLeft'?-2:2)))}%`);});
window.addEventListener('beforeunload',event=>{if($('save-status').textContent==='Unsaved changes'){event.preventDefault();event.returnValue='';}});
(async()=>{await populateQuestions();const requested=Number(new URLSearchParams(location.search).get('question')||31);await loadQuestion(requested);})().catch(error=>{$('problem-content').innerHTML=`<h1>Could not open the workspace</h1><p>${escapeHtml(error.message)}</p>`;});
