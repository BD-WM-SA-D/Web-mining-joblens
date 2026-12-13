const $=s=>document.querySelector(s), app=$('#app'), modal=$('dialog')
const esc=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt()+';')
const icon=(name,fill=false)=>`<svg aria-hidden="true" viewBox="0 0 24 24" fill="${fill?'currentColor':'none'}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${icons[name]}</svg>`
const prefs={dao_tao:['GraduationCap','Training'],can_bang_cuoc_song:['Clock3','Flexible work'],thiet_bi:['Laptop','Equipment'],phu_cap:['Wallet','Allowances'],thang_tien:['TrendingUp','Career growth']}
const samples=[['Palette','Canva and CapCut'],['ChartNoAxesCombined','I analyze data using Python, SQL and Excel.'],['CodeXml','Tôi biết kiểm thử phần mềm và thiết kế hệ thống.']]
const actions={}, saved=new Set()
try{for(const id of JSON.parse(localStorage.getItem('jl.tinix.saved')||'[]'))saved.add(id)}catch{}
let detected=[],year='',mode='hybrid',outside=0,offset=0
let pool=0,stats={},matches=0,jobs=[], labels={}, skills=new Set(), manual=new Set(), wishes=new Set(), query='', ranked=[],  page='home', fromSaved='home', timer, revision=0
const job=id=>jobs.find(j=>j.id===id)
const label=id=>labels[id]||id
function tell(text){clearTimeout(timer);$('#notice').textContent=text;timer=setTimeout(()=>$('#notice').textContent='',3600)}
async function request(url,payload){
 const r=await fetch(url,payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{})
 if(!r.ok)throw Error('The search service is unavailable. Please retry.')
 return r.json()
}
function nav(){
 $('#new').hidden=page==='home'
 $('#new').innerHTML=icon('PenLine')+'New search'
 $('#new').ariaLabel='New search'
 $('#saved').innerHTML=icon('Bookmark')+'Saved jobs'+(saved.size?' <b>'+saved.size+'</b>':'')
 $('#help').innerHTML=icon('CircleHelp')
}
function screen(name,html){
 page=name;nav();app.className=name==='home'?'':'results';app.innerHTML=html;window.scrollTo(0,0)
}
function openDialog(title,body){
 modal.innerHTML=`<div class="row"><h2 id="dialogtitle">${esc(title)}</h2><button class="icon close" data-action="close" aria-label="Close">${icon('X')}</button></div>${body}`
 if(!modal.open)modal.showModal();modal.scrollTop=0
}
actions.close=()=>modal.close()
modal.onclick=e=>{if(e.target===modal){const b=modal.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)modal.close()}}
function help(){
 openDialog('How JobLens works',`<p>The dictionary covers ${stats.searchable.toLocaleString("en-US")} of ${stats.total.toLocaleString("en-US")} cleaned Tinix records (2022–2026). These are historical listings, so availability may have changed. No sign-in or external AI service is needed.</p>
 <h3>1. Describe your skills</h3><p>Paste English or Vietnamese text, or choose from the skills in these jobs. PhoBERT tags your text locally. The dictionary adds known aliases. New phrases are searched in titles, duties and requirements.</p>
 <h3>2. Compare the matches</h3><p>Only jobs with at least one shared skill appear. More shared skills rank higher. If two jobs tie, coverage helps separate them.</p>
 <h3>3. Choose a preference</h3><p>Each job can earn up to 0.30 extra points for benefits you want. Open a role to check the original evidence. Scores are ranking values, not hiring probabilities.</p>
 <h3>Privacy</h3><p>Only saved job IDs stay in your browser. Your profile stays in memory until you refresh or start a new search.</p>
 <button class="cta" data-action="close">Got it</button>`)
}
function tagHTML(){
 return [...skills].map(k=>`<button class="chip" data-action="remove" data-id="${esc(k)}" aria-label="Remove ${esc(label(k))}">${esc(label(k))}${icon('X')}</button>`).join('')
}
function home(clear=false){
 revision++
 if(clear){year='';mode='hybrid';detected=[];query='';manual.clear();skills.clear();wishes.clear();ranked=[]}
 screen('home',`<div class="hero"><img src="telescope.png" alt=""><h1>What’s your <em>next move?</em></h1><p>Search ${stats.total.toLocaleString("en-US")} historical postings with PhoBERT and skill aliases.</p></div>
 <form class="composer"><textarea aria-label="Your skills and experience" maxlength="20000" rows="3" placeholder="Describe your experience or paste your skills here…"></textarea>
 <div class="hstack" id="tags">${tagHTML()}</div>
 <div class="tools"><div class="hstack"><button type="button" class="soft" data-action="skills">${icon('Plus')}Add skills</button><button type="button" class="soft ${wishes.size?'active':''}" data-action="preferences">${icon('SlidersHorizontal')}Preferences${wishes.size?' · '+wishes.size:''}</button></div>
 <button type="submit" class="send" aria-label="Find jobs" title="Find jobs (Enter)">${icon('ArrowUp')}</button></div></form>
 <div class="examples"><div class="label">Try an example</div>${samples.map(([ic,text],i)=>`<button class="pick" data-action="example" data-id="${i}"><span class="tile ${['a','b','c'][i]}">${icon(ic)}</span>${text}${icon('ArrowUpRight')}</button>`).join('')}</div>`)
 const ta=$('textarea');ta.value=query
 ta.oninput=()=>{query=ta.value;ta.style.height='auto';ta.style.height=ta.scrollHeight+'px'}
 ta.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();start()}}
 $('form').onsubmit=e=>{e.preventDefault();start()}
 if(clear)ta.focus()
}
actions.example=i=>{skills.clear();query=samples[i][1];$('textarea').value=query;$('#tags').innerHTML='';start()}
actions.remove=k=>{
 skills.delete(k);manual.delete(k)
 if(page==='home')$('#tags').innerHTML=tagHTML()
 else if(skills.size)rank()
 else{query='';home()}
}
actions.skills=()=>{
 const temp=new Set(skills)
 openDialog('Add skills',`<p>Choose skills from the Tinix archive.</p><input autofocus aria-label="Search skills" placeholder="Search skills…" type="search"><div class="grid"></div><div class="row bottom"><button class="text" id="clear">Clear</button><button class="cta" id="apply">Done</button></div>`)
 const paint=()=>{
 let list=Object.keys(labels).filter(k=>label(k).toLowerCase().includes($('input').value.trim().toLowerCase())).sort((a,b)=>label(a).localeCompare(label(b)))
 $('.grid').innerHTML=list.map(k=>`<button class="chip" data-key="${esc(k)}" aria-pressed="${temp.has(k)}">${temp.has(k)?icon('Check'):''}${esc(label(k))}</button>`).join('')||'<p>No matching skills in this demo.</p>'
 }
 paint();$('input').oninput=paint
 $('.grid').onclick=e=>{let b=e.target.closest('button');if(!b)return;let k=b.dataset.key;temp.has(k)?temp.delete(k):temp.add(k);paint();[...$('.grid').children].find(t=>t.dataset.key===k)?.focus({preventScroll:true})}
 $('#clear').onclick=()=>{temp.clear();paint()}
 $('#apply').onclick=()=>{if(page==='results'){
 for(const k of temp)if(!skills.has(k))manual.add(k)
 for(const k of manual)if(!temp.has(k))manual.delete(k)
 }
 skills=temp;modal.close();if(page==='home')$('#tags').innerHTML=tagHTML();else if(skills.size)rank();else{query='';home()}}
}
actions.preferences=()=>{
 let temp=new Set(wishes)
 openDialog('What matters to you?',`<p>Jobs that mention your preferences get a boost.</p>${Object.entries(prefs).map(([id,[ic,name]])=>`<button data-key="${id}" class="option" aria-pressed="${temp.has(id)}">${icon(ic)}<span>${name}</span>${icon(temp.has(id)?'Check':'Plus')}</button>`).join('')}<div class="row bottom"><button class="text" id="clear">Reset</button><button class="cta" id="apply">Apply preferences</button></div>`)
 function paint(){for(const el of document.querySelectorAll('.option')){let on=temp.has(el.dataset.key);el.setAttribute('aria-pressed',on);el.lastElementChild.outerHTML=icon(on?'Check':'Plus')}}
 for(const el of document.querySelectorAll('.option'))el.onclick=()=>{let k=el.dataset.key;temp.has(k)?temp.delete(k):temp.add(k);paint()}
 $('#clear').onclick=()=>{temp.clear();paint()}
 $('#apply').onclick=()=>{wishes=temp;modal.close();home()}
}
async function start(){
 if($('.send').disabled)return
 if(!query.trim()&&!skills.size){$('textarea').focus();tell('Describe a skill or choose an example below.');return}
 let id=++revision
 $('.send').disabled=true;$('.send').setAttribute('aria-busy','true')
 try{
 const found=new Set(skills)
 if(query.trim()){
 const data=await request('/v1/skills:extract',{text:query.trim()})
 if(id!==revision)return
 detected=data.skills
 for(const item of data.skills){found.add(item.skill_id);labels[item.skill_id]??=item.label}
 // Match short canonical terms such as sql.
 for(const [key,v] of Object.entries(labels)){
  if(/^[a-z]{2,4}$/i.test(v)&&new RegExp('\\b'+v+'\\b','i').test(query))found.add(key)
 }
 }
 if(!found.size){tell('No skills recognized. Try “Add skills” or enter Python, SQL or Canva.');return}
 if(found.size>50){tell('Please choose up to 50 skills.');return}
 manual=new Set(skills);skills=found;await rank()
 }catch(e){tell(e.message)}
 finally{if($('.send')){$('.send').disabled=false;$('.send').removeAttribute('aria-busy')}}
}
async function rank(focus,skip=0){
 const id=++revision, payload={skill_ids:[...skills],k:50,mode,year:year?Number(year):null,offset:skip}
 try{
 const data=await request('/v1/recommend',{...payload,preferred_benefits:[...wishes]})
 if(id!==revision)return
 pool=data.pool_size;offset=skip;outside=data.outside_dictionary;ranked=data.items;
 for(const j of data.jobs)for(const [k,v] of Object.entries(j.surfaces||{}))labels[k]??=v;matches=data.matches
 jobs=[...jobs.filter(j=>saved.has(j.id)&&!data.jobs.some(r=>r.id===j.id)),...data.jobs]
 results()
 if(focus)document.querySelector('[data-id="'+focus+'"]')?.focus({preventScroll:true})
 }catch(e){tell(e.message);home()}
}
actions.toggle=k=>{wishes.has(k)?wishes.delete(k):wishes.add(k);rank(k)}
actions.inspect=()=>{
 const rows=[...skills].map(k=>{
 const t=detected.find(x=>x.skill_id===k)
 return '<tr><th>'+esc(label(k))+'</th><td>'+esc(t?.source||'Selected')+'</td><td>'+(k.startsWith('text:')?'Exact phrase':'Skill ID')+'</td></tr>'
 }).join('')
 openDialog('How your skills were found',`<p>Local model · ${esc(stats.model)} · SHA-256 <code>${esc(stats.weights_sha256.slice(0,12))}</code>. Review the tags and remove any mistakes.</p><table><thead><tr><th>Skill</th><th>Source</th><th>Search</th></tr></thead><tbody>${rows}</tbody></table><p>${outside.toLocaleString('en-US')} matches have no skills in the original dictionary index. A phrase match shows that a term occurs, not that it is required.</p><button class="cta" data-action="close">Done</button>`)
}
actions.next=()=>rank(null,offset+50)
actions.previous=()=>rank(null,offset-50)
actions.audit=async id=>{
 const j=job(id), btn=$('[data-action=audit]')
 btn.disabled=true;btn.textContent='Reading job text…'
 try{
 const data=await request('/v1/skills:extract',{text:[j.title,j.duties,j.requirements].join('\\n').slice(0,20000)})
 if(!btn.isConnected)return
 btn.outerHTML='<h3>Skills detected on demand</h3><p>This analysis does not change the current rank.</p><div class="hstack">'+(data.skills.map(t=>'<span class="pill">'+esc(t.label)+' · '+esc(t.source)+'</span>').join('')||'No skills detected.')+'</div>'
 }catch{btn.disabled=false;btn.textContent='Retry analysis'}
}
function results(){
 screen('results',`<button class="text back" data-action="edit">${icon('ArrowLeft')}Edit search</button>
 <h2>Jobs for your skills</h2><p class="sub"><button class="text" data-action="inspect">Inspect skill sources ${icon("Info")}</button></p>
 <div class="hstack">${tagHTML()}<button class="soft" data-action="skills">${icon('Plus')}Skills</button></div>
 <div class="hstack filters"><select id="mode" aria-label="Retrieval"><option value="hybrid">PhoBERT + dictionary</option><option value="dictionary">Skill IDs only</option><option value="wm2">PhoBERT job index</option></select><select id="year" aria-label="Posting year"><option value="">All years</option>${[2026,2025,2024,2023,2022].map(y=>`<option>${y}</option>`).join("")}</select></div>
 ${mode==='wm2'?'<p class="sub">PhoBERT index · '+pool.toLocaleString('en-US')+' / '+stats.total.toLocaleString('en-US')+' jobs processed. '+(pool<stats.total?'Partial archive. Counts differ from the full search.':'Full archive.')+'</p>':''}
 <div class="section"><div class="label">Prioritize benefits</div><div class="hstack">${Object.entries(prefs).map(([k,[ic,name]])=>`<button class="chip" data-action="toggle" data-id="${k}" aria-pressed="${wishes.has(k)}">${icon(wishes.has(k)?'Check':ic)}${name}</button>`).join('')}</div></div>
 <div class="line"><strong aria-live="polite">${offset?`${offset+1}–${offset+ranked.length}`:`Top ${ranked.length}`} of ${matches.toLocaleString("en-US")} matches</strong><button class="text" data-action="why">${wishes.size?'Compare rankings':'Ranked by skills'} ${icon('Info')}</button></div>
 ${ranked.map((m,i)=>card(job(m.job_uid),m,i)).join('')||'<div class="empty"><h3>No matches for those skills</h3><p>Try another skill from the Tinix archive.</p><button class="cta" data-action="skills">Browse skills</button></div>'}
 <div class="row">${offset?'<button class="soft" data-action="previous">Previous</button>':''}${offset+50<matches?'<button class="soft" data-action="next">Next 50 →</button>':''}</div>`)
 $('#mode').querySelector('[value=wm2]').disabled=!stats.has_wm2;$('#mode').value=mode;$('#year').value=year
 $('#mode').onchange=e=>{mode=e.target.value;rank()};$('#year').onchange=e=>{year=e.target.value;rank()}
}
actions.edit=()=>{skills=new Set(manual);home();$('textarea').focus()}
actions.why=()=>{
 if(!wishes.size){help();return}
 const table=ranked.map((m,i)=>{
 const j=job(m.job_uid), before=m.original_rank-1
 return `<tr><th scope="row">${esc(j.title)}</th><td>#${before+1}<small>${m.original_score.toFixed(2)} pts</small></td><td class="${before>i+offset?'higher':''}">#${offset+i+1}<small>${score(m)} pts</small></td></tr>`
 }).join('')
 openDialog('Compare rankings',`<p>Ranks across all matching jobs. The second ranking adds a bonus for ${[...wishes].map(k=>prefs[k][1].toLowerCase()).join(', ')}.</p><table><thead><tr><th>Job</th><th>Skills only</th><th>With bonus</th></tr></thead><tbody>${table}</tbody></table><p>Both columns use the same normalized skill scores. The bonus is 0.30 × the share of your preferences met.</p><button class="cta" data-action="close">Back to matches</button>`)
}
function evidence(m){
 return (m?.matched_benefits||[]).map(b=>`<p class="evidence">${esc(b.evidence)}</p>`).join('')
}
function tags(j,m){
 return j.skills.map(k=>`<span class="pill ${m&&!m.matched_skill_ids.includes(k)?'gap':''}">${m&&m.matched_skill_ids.includes(k)?icon('Check'):''}${esc(label(k))}${m&&!m.matched_skill_ids.includes(k)?' · gap':''}</span>`).join('')
}
function bookmark(j){
 return `<button class="icon save ${saved.has(j.id)?'bookmarked':''}" data-action="save" data-id="${j.id}" aria-label="${saved.has(j.id)?'Unsave':'Save'} ${esc(j.title)}" aria-pressed="${saved.has(j.id)}">${icon('Bookmark',saved.has(j.id))}</button>`
}
function meta(j){return `<div class="meta">${esc(j.company)} · ${esc(j.city)} · ${esc(j.salary||"—")} · ${j.year}</div>`}
function score(m){return m.score.toFixed(2)}
function card(j,m,i){
 const c=['#ffe2cd','#e2e6ff','#d8f0e5','#f3e1f3','#f7edbe'][jobs.indexOf(j)%5], n=m?m.original_rank-1-offset:-1
 return `<article class="job"><span class="mono" style="background:${c}">${esc(j.company[0])}</span><div class="body">
 <div class="row"><h3><button data-action="details" data-id="${j.id}">${esc(j.title)}</button>${m&&n>i?'<span class="pill up">↑ '+(n-i)+' with preferences</span>':''}</h3>${bookmark(j)}</div>
 ${meta(j)}<div class="hstack">${tags(j,m)}</div>${evidence(m)}
 <button class="text" data-action="details" data-id="${j.id}">${m?'Why this match? · '+score(m)+' pts':'View details'} ${icon('ChevronRight')}</button>
 </div></article>`
}
actions.details=k=>{
 const j=job(k),m=ranked.find(a=>a.job_uid===k)

 openDialog(j.title,`${meta(j)}<details><summary>Original posting · Tinix #${j.id}</summary><p>${esc(j.duties)}</p><p>${esc(j.requirements)}</p></details><button class="text" data-action="audit" data-id="${j.id}">Run PhoBERT on this posting</button><h3>${m?'Your skill match':'Skills listed'}</h3><div class="hstack">${tags(j,m)}</div>
 ${m&&m.missing_skill_ids.length?'<p>Gaps are skills the job mentions that are missing from your profile.</p>':''}
 ${Object.keys(j.benefits).length?'<h3>From the listing</h3>':''}${Object.entries(j.benefits).map(([k,v])=>`<p class="evidence"><b>${prefs[k][1]}</b><br>“${esc(v)}”</p>`).join('')}
 ${m?`<h3>Why this match?</h3><p>${m.matched_skill_ids.length} of ${j.skills.length} skills matched${wishes.size?' · '+m.matched_benefits.length+' of '+wishes.size+' preferences met':''}</p>
 <details open><summary>Score breakdown</summary>
 <div class="row"><span>Normalized skill score</span><b>${m.original_score.toFixed(2)}</b></div>
 <div class="row"><span>Benefit bonus</span><b>+ ${wishes.size?(0.3*m.matched_benefits.length/wishes.size).toFixed(2):'0.00'}</b></div>
 <div class="row"><span>Ranking score</span><b>${score(m)} pts</b></div>
 Skills count first, with a small bonus for coverage. We divide by the best skill score, then add up to 0.30 for benefits. This score is not a probability.</details>`:''}
 <div class="row bottom"><span class="label">Tinix #${j.id} · ${j.year}</span><button class="cta" data-action="save" data-id="${k}">${icon('Bookmark',saved.has(k))}${saved.has(k)?'Remove from saved':'Save job'}</button></div>`)
}
actions.save=k=>{
 const on=!saved.has(k);on?saved.add(k):saved.delete(k)
 try{localStorage.setItem('jl.tinix.saved',JSON.stringify([...saved]))}catch{tell('Saved only for this session.')}
 if(modal.open)modal.close()
 if(page==='saved')showSaved()
 else{nav();const btn=app.querySelector('.save[data-id="'+k+'"]');if(btn){btn.outerHTML=bookmark(job(k));app.querySelector('.save[data-id="'+k+'"]').focus({preventScroll:true})}}
 tell(on?'Job saved':'Removed from saved')
}
function showSaved(){
 if(page!=='saved')fromSaved=page
 revision++
 screen('saved',`<button class="text back" data-action="back">${icon('ArrowLeft')}Back to search</button><h2>Saved jobs</h2>
 <p class="sub">Your shortlist stays in this browser.</p>${[...saved].reverse().map(job).filter(Boolean).map(j=>card(j,null,0)).join('')||'<div class="empty"><h3>No saved jobs yet</h3><p>Use the bookmark on a job to keep it here.</p><button class="cta" data-action="back">Find jobs</button></div>'}`)
}
actions.back=()=>fromSaved==='results'?results():home()
document.onclick=e=>{const btn=e.target.closest('[data-action]');if(btn)actions[btn.dataset.action]?.(btn.dataset.id)}
$('#new').onclick=()=>home(true)
$('.brand').onclick=e=>{e.preventDefault();home(true)}
async function showCoverage(){
 const refresh=modal.open
 const c=await request('/coverage'), r=c.progress
 if(refresh&&!modal.open)return
 if(!r.n){tell('Run python -m demo.census to build the index.');return}
 const fmt=n=>n.toLocaleString('en-US')
 const pct=n=>(100*n/r.n).toFixed(1)+'%'
 const row=(name,n)=>'<tr><th>'+name+'</th><td>'+fmt(n)+'</td><td>'+pct(n)+'</td></tr>'
 openDialog('Job coverage',`<p>${c.complete?'Full archive':'In progress · partial results'} · ${fmt(r.n)} of ${fmt(c.total)} postings</p>
 <progress style="width:100%;accent-color:#b0192c" value="${r.n}" max="${c.total}"></progress>
 <p>Postings with at least one detected skill, measured on the same ${fmt(r.n)} records.</p>
 <table><thead><tr><th>Extractor</th><th>Jobs</th><th>Share</th></tr></thead><tbody>
 ${row('Dictionary',r.dictionary)}${row('PhoBERT',r.phobert)}${row('Either method',r.union)}</tbody></table>
 <p>PhoBERT covers ${fmt(r.added)} jobs missed by the dictionary. The dictionary alone covers ${fmt(r.lost)} jobs missed by PhoBERT.</p>
 <p>Slide 6 uses the first 512 postings. Coverage does not measure correctness. The archived TopCV evaluation reports 73.0% strict span F1 across three seeds.</p>
 <div class="row"><button class="soft" data-action="coverage">Refresh</button><button class="cta" data-action="close">Done</button></div>`)
}
actions.coverage=()=>showCoverage().catch(()=>tell('Could not load coverage.'))
$('#help').onclick=$('#about').onclick=help
$('#saved').onclick=()=>page==='saved'?actions.back():showSaved()
async function init(){
 try{
 const data=await request('/demo-data');stats=data;labels=data.labels;jobs=saved.size?await request("/saved",[...saved]):[]
 for(const k of saved)if(!job(k))saved.delete(k)
 home()
 }catch{screen('home','<div class="empty"><p>Could not load the Tinix archive.</p><button class="cta" onclick="location.reload()">Retry</button></div>')}
}
init()
