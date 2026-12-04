'use strict';
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state = {user:null,csrf:'',accessToken:'',view:'overview',options:{sectors:[],reasons:[],employees:[],supervisors:[]},page:1,total:0,record:null,users:[],userEdit:null,load:0,badgeLoad:0};
const statusLabels = {registered:'Registrado',review:'Conferir',reviewed:'Conferido',cancelled:'Cancelado'};
const isPending = status => status==='registered'||status==='review';
const roleLabels = {admin:'Administrador',editor:'Editor do setor',reader:'Leitor — todos os setores'};
const fieldLabels = {event_date:'Data',sector_id:'Setor',employee_name:'Colaborador',observation:'Observação',supervisor:'Responsável',reasons:'Motivos',status:'Situação',review_note:'Nota de conferência',cancellation_note:'Motivo do cancelamento'};
const canEdit = () => state.user?.role==='admin';
const canCreate = () => canEdit() || (state.user?.role==='editor' && !!state.user.sector_id);
const canViewAll = () => state.user?.role==='admin'||state.user?.role==='reader';
const numberFormatter = new Intl.NumberFormat('pt-BR');
const timeFormatter = new Intl.DateTimeFormat('pt-BR',{dateStyle:'short',timeStyle:'short',timeZone:'America/Sao_Paulo'});
const dayFormatter = new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Sao_Paulo'});
const number = value => numberFormatter.format(value);
let serverClock=Date.now(),serverClockReadAt=performance.now(),lastInputAt=-Infinity,viewController=null;
// A atualização automática da lista não conta como atividade do usuário.
let lastUserActivity=performance.now(),activitySequence=1,acknowledgedActivity=0,sessionIdleMilliseconds=30*60*1000,idleExpiring=false;
function noteActivity(){if(!state.user)return;lastUserActivity=performance.now();++activitySequence;}
async function expireIdleSession(){if(!state.user||idleExpiring)return;idleExpiring=true;try{await api('api/logout',{method:'POST'});}catch{}finally{showLogin();toast('Sessão encerrada por inatividade. Entre novamente.');idleExpiring=false;}}
function checkIdleSession(){if(state.user&&performance.now()-lastUserActivity>=sessionIdleMilliseconds)expireIdleSession();}
const automaticDate = () => dayFormatter.format(new Date(serverClock+performance.now()-serverClockReadAt));
const recentTyping = () => performance.now()-lastInputAt<1000;
const dateLabel = value => value ? String(value).slice(0,10).split('-').reverse().join('/') : 'Não informada';
function timeLabel(value){if(!value)return '';return timeFormatter.format(new Date(value.endsWith('Z')?value:value+'Z'));}
function reasonLabel(code){return state.options.reasons.find(item=>item.code===code)?.label || code;}
function errorAt(id,message){$(id).textContent=message||'';$(id).hidden=!message;}
let toastTimer;
function toast(message,isError=false){clearTimeout(toastTimer);$('toast').textContent=message;$('toast').classList.toggle('error',isError);$('toast').hidden=false;toastTimer=setTimeout(()=>$('toast').hidden=true,6000);}
async function requestApi(path,options={}){
  if(state.user&&path!=='api/logout'&&performance.now()-lastUserActivity>=sessionIdleMilliseconds){await expireIdleSession();throw new Error('Sessão encerrada por inatividade. Entre novamente.');}
  const headers={'Content-Type':'application/json',...(options.headers||{})};
  const requestToken=state.accessToken;
  const sentActivity=activitySequence;
  if(state.accessToken&&sentActivity>acknowledgedActivity)headers['X-HSG-Activity']='1';
  if(state.accessToken)headers.Authorization='Bearer '+state.accessToken;
  if(options.method && options.method!=='GET')headers['X-CSRF-Token']=state.csrf;
  const response=await fetch(path,{...options,headers,credentials:'same-origin',cache:'no-store'});
  if(requestToken&&state.accessToken!==requestToken&&path!=='api/logout')throw new Error('A sessão desta solicitação foi encerrada.');
  if(headers['X-HSG-Activity'])acknowledgedActivity=Math.max(acknowledgedActivity,sentActivity);
  const responseTime=Date.parse(response.headers.get('Date')||'');if(Number.isFinite(responseTime)){serverClock=responseTime;serverClockReadAt=performance.now();}
  if(!response.ok){const data=await response.json();if(response.status===401 && path!=='api/login'){if(data.csrf)state.csrf=data.csrf;showLogin();}throw new Error(data.error||'Não foi possível concluir a operação.');}
  return response;
}
async function api(path,options={}){return (await requestApi(path,options)).json();}
function queryParams(){
  const params=new URLSearchParams();
  const map={'filter-query':'q','filter-sector':'sector','filter-reason':'reason','filter-from':'date_from','filter-to':'date_to'};
  for(const [id,key] of Object.entries(map))if($(id).value)params.set(key,$(id).value);
  const status=state.view==='review'?'pending':$('filter-status').value;
  if(status==='all')params.set('include_cancelled','1');else if(status)params.set('status',status);
  return params;
}
function showLogin(){state.user=null;state.accessToken='';state.record=null;state.users=[];state.options={sectors:[],reasons:[],employees:[],supervisors:[]};state.userEdit=null;++state.load;++state.badgeLoad;viewController?.abort();document.querySelectorAll('dialog[open]').forEach(dialog=>dialog.close());for(const id of ['records-body','users-body','print-area','record-source','record-history','employee-options','supervisor-options'])$(id).innerHTML='';for(const id of ['record-form','password-form','user-form','cancel-form'])$(id).reset();for(const id of ['filter-query','filter-sector','filter-reason','filter-from','filter-to','filter-status'])$(id).value='';$('shell').hidden=true;$('login-view').hidden=false;$('initial-loading').hidden=true;$('login-password').value='';$('login-username').focus();}
function userInfo(){
  $('user-label').textContent=state.user.role==='editor'&&state.user.display_name!==state.user.sector_name?state.user.display_name+' · '+state.user.sector_name:state.user.display_name;
  $('user-avatar').textContent=state.user.display_name.split(/\s+/).map(word=>word[0]).slice(0,2).join('').toUpperCase();
  $('users-nav').hidden=state.user.role!=='admin';
  $('password-open').hidden=false;
}
async function ready(){
  $('login-view').hidden=true;$('shell').hidden=false;$('initial-loading').hidden=true;userInfo();
  await loadOptions();
  const requested=location.hash.slice(1);
  await setView(['overview','records','review','users'].includes(requested)?requested:'overview');
}
async function loadOptions(){
  state.options=await api('api/options');
  const sectorOptions=state.options.sectors.filter(item=>item.active).map(item=>`<option value="${item.id}">${esc(item.name)}</option>`).join('');
  const filterSector=$('filter-sector').value;
  $('filter-sector').innerHTML=(canViewAll()?'<option value="">Todos os setores</option>':'')+sectorOptions;$('filter-sector').value=canViewAll()?filterSector:String(state.user.sector_id);$('filter-sector').disabled=!canViewAll();
  $('record-sector').innerHTML=(canEdit()?'<option value="">Selecione o setor</option>':'')+sectorOptions;
  $('user-role').innerHTML='<option value="">Selecione o perfil ou setor</option><option value="admin">Administrador</option><option value="reader">Leitor — todos os setores</option><optgroup label="Editores por setor">'+state.options.sectors.filter(item=>item.active).map(item=>`<option value="sector:${item.id}">${esc(item.name)}</option>`).join('')+'</optgroup>';
  const filterReason=$('filter-reason').value;
  $('filter-reason').innerHTML='<option value="">Todos os motivos</option>'+state.options.reasons.map(item=>`<option value="${esc(item.code)}">${esc(item.label)}</option>`).join('');$('filter-reason').value=filterReason;
  $('record-reasons').innerHTML=state.options.reasons.map(item=>`<label><input type="checkbox" name="reason" value="${esc(item.code)}">${esc(item.label)}</label>`).join('');
  $('employee-options').innerHTML=state.options.employees.map(name=>`<option value="${esc(name)}"></option>`).join('');
  $('supervisor-options').innerHTML=state.options.supervisors.map(name=>`<option value="${esc(name)}"></option>`).join('');
}
async function refreshBadge(){const requestId=++state.badgeLoad;const data=await api('api/review-count');if(requestId!==state.badgeLoad||!state.user)return;$('review-badge').textContent=number(data.total);$('review-badge').hidden=data.total===0;}
let refreshPromise=null;
let refreshRequested=false;
let optionsRequested=false;
let skipRecordCloseRefresh=false;
function closeSavedRecord(){const dialog=$('record-dialog');if(dialog.open){skipRecordCloseRefresh=true;dialog.close();}}
function refreshData({withOptions=false}={}){
  if(!state.user)return Promise.resolve();
  refreshRequested=true;optionsRequested=optionsRequested||withOptions;
  ++state.load;viewController?.abort();
  if(refreshPromise)return refreshPromise;
  const button=$('refresh-records');button.disabled=true;button.textContent='Atualizando…';
  refreshPromise=(async()=>{
    try{
      while(refreshRequested&&state.user){
        refreshRequested=false;
        const updateOptions=optionsRequested;optionsRequested=false;
        if(updateOptions)await loadOptions();
        await Promise.all([loadView(),refreshBadge()]);
      }
    }finally{button.disabled=false;button.textContent='Atualizar';$('main').removeAttribute('aria-busy');refreshPromise=null;}
  })();
  return refreshPromise;
}
function refreshAutomatically(){
  if(!state.user||document.hidden||refreshPromise||recentTyping()||document.querySelector('dialog[open]')||$('main').getAttribute('aria-busy')==='true'||!['overview','records','review'].includes(state.view))return;
  refreshData().catch(()=>{});
}
const viewTitles={overview:['Visão geral','Acompanhe as justificativas e as conferências da equipe.'],records:['Justificativas de ponto','Consulte, registre e acompanhe as ocorrências de todos os setores.'],review:['Conferência de registros','Confira as justificativas cadastradas e as pendências antes de concluir.'],users:['Usuários e acessos','Organize os acessos da equipe e os perfis de utilização.']};
async function setView(view){
  if(!Object.hasOwn(viewTitles,view))view='overview';
  if(view==='users'&&state.user.role!=='admin')view='overview';
  state.view=view;state.page=1;history.replaceState(null,'','#'+view);
  document.querySelectorAll('[data-view]').forEach(button=>button.classList.toggle('active',button.dataset.view===view));
  $('page-heading').textContent=viewTitles[view][0];$('page-subtitle').textContent=viewTitles[view][1];
  if(state.user.role==='editor')$('page-subtitle').textContent=view==='review'?'Consulte as pendências do seu setor. A conferência é realizada pelo administrador.':'Registros do setor '+state.user.sector_name+'.';
  if(state.user.role==='reader')$('page-subtitle').textContent=view==='review'?'Consulte as pendências de todos os setores. A conferência é realizada pelo administrador.':'Acesso de leitura às justificativas de todos os setores.';
  for(const name of ['overview','records','users'])$(name+'-view').hidden=!(name===view||(name==='records'&&view==='review'));
  $('filter-panel').hidden=view==='users';$('status-filter').hidden=view==='review';
  $('new-record').hidden=!canCreate()||view==='users';$('new-user').hidden=view!=='users';
  $('table-heading').textContent=view==='review'?'Aguardando conferência':'Justificativas';
  try{await refreshData();}catch(error){toast(error.message,true);}
}
async function loadView(){
  const loadId=++state.load;const view=state.view;const userId=state.user?.id;$('main').setAttribute('aria-busy','true');
  const controller=new AbortController();viewController=controller;const options={signal:controller.signal};
  try{
    if(state.view==='overview'){
      const data=await api('api/stats?'+queryParams(),options);if(loadId!==state.load||state.view!==view||state.user?.id!==userId||document.querySelector('dialog[open]'))return;
      $('metric-total').textContent=number(data.total);$('metric-review').textContent=number(data.review);$('metric-employees').textContent=number(data.employees);$('metric-sectors').textContent=number(data.sectors);
      const maxSector=Math.max(1,...data.by_sector.map(item=>item.total));
      $('sector-chart').innerHTML=data.by_sector.length?data.by_sector.map(item=>`<button class="bar-row" data-sector-name="${esc(item.name)}"><span>${esc(item.name)}</span><span class="bar-track"><span class="bar-fill" style="display:block;width:${item.total/maxSector*100}%"></span></span><strong>${number(item.total)}</strong></button>`).join(''):'<div class="empty-state">Nenhum registro nos filtros selecionados.</div>';
      const counts=new Map(data.by_reason.map(item=>[item.code,item.total]));
      $('reason-chart').innerHTML=state.options.reasons.map(item=>`<button class="reason-row" data-reason="${esc(item.code)}"><span class="reason-swatch ${esc(item.code)}"></span><span>${esc(item.label)}</span><strong>${number(counts.get(item.code)||0)}</strong></button>`).join('');
      const maxMonth=Math.max(1,...data.by_month.map(item=>item.total));
      $('month-chart').innerHTML=data.by_month.length?data.by_month.map(item=>`<div class="month-item"><strong>${number(item.total)}</strong><div class="month-track"><span class="month-fill" style="height:${item.total/maxMonth*100}%"></span></div><span>${esc(item.month.slice(5)+'/'+item.month.slice(0,4))}</span></div>`).join(''):'<p class="muted">Nenhuma data preenchida nos registros selecionados.</p>';
    }else if(['records','review'].includes(state.view)){
      $('table-count').textContent='Carregando registros…';
      const params=queryParams();params.set('page',state.page);params.set('page_size',$('page-size').value);
      const data=await api('api/records?'+params,options);if(loadId!==state.load||state.view!==view||state.user?.id!==userId||document.querySelector('dialog[open]'))return;
      const lastPage=Math.max(1,Math.ceil(data.total/data.page_size));
      if(state.page>lastPage){state.page=lastPage;return await loadView();}
      state.total=data.total;renderRecords(data);
    }else if(state.view==='users'){
      const users=await api('api/users',options);if(loadId!==state.load||state.view!==view||state.user?.id!==userId||document.querySelector('dialog[open]'))return;state.users=users;renderUsers();
    }
  }catch(error){if(error.name!=='AbortError')throw error;}finally{if(viewController===controller)viewController=null;if(loadId===state.load)$('main').removeAttribute('aria-busy');}
}
function renderRecords(data){
  $('table-count').textContent=number(data.total)+(data.total===1?' registro encontrado':' registros encontrados');
  $('records-body').innerHTML=data.items.map(item=>`<tr><td class="date-cell">${esc(dateLabel(item.event_date))}</td><td class="person-name">${esc(item.employee_name||'Não informado')}</td><td class="record-sector">${esc(item.sector)}</td><td><div class="reason-tags">${item.reasons.length?item.reasons.map(code=>`<span class="reason-tag">${esc(reasonLabel(code))}</span>`).join(''):'<span class="muted">Não marcado</span>'}</div></td><td>${esc(item.supervisor||'Não informado')}</td><td><span class="status-pill ${esc(item.status)}" title="${esc(item.status==='registered'?'Cadastro recebido; aguarda conferência do administrador.':item.review_flags.join('; '))}">${statusLabels[item.status]}</span></td><td><button class="text-button" data-record-id="${item.id}" aria-label="Abrir justificativa de ${esc(item.employee_name||'colaborador não informado')}">${isPending(item.status)&&canEdit()?'Conferir':'Abrir'}</button></td></tr>`).join('');
  $('record-empty').hidden=data.total!==0;
  const pages=Math.max(1,Math.ceil(data.total/data.page_size));
  $('page-label').textContent=`Página ${number(state.page)} de ${number(pages)}`;
  $('previous-page').disabled=state.page<=1;$('next-page').disabled=state.page>=pages;
}
function sourceMarkup(item){
  if(!item.source_row_id)return '';
  const cells=item.source_cells||{};const fields={};
  for(const [coordinate,cell] of Object.entries(cells))fields[coordinate.replace(/\d+$/,'')]=cell.value;
  const extended=['CME','Farmacia','Nutrição','Higienização','Recepção'].includes(item.source_sheet.trim());
  const values=[['Data',fields.A?dateOrRaw(fields.A):'Em branco'],['Colaborador',fields.B||'Em branco'],['Motivo',fields[extended?'D':'C']||'Em branco'],['Observação',fields[extended?'E':'D']||'Em branco'],['Responsável',fields[extended?'F':'E']||'Em branco']];
  return `<details class="source-details"><summary>Origem na planilha</summary><div class="source-content"><p>${esc(item.source_filename)}<br>Aba <strong>${esc(item.source_sheet.trim())}</strong>, linha <strong>${item.source_row}</strong>. Valores originais:</p><table class="source-table"><tbody>${values.map(([label,value])=>`<tr><td>${label}</td><td>${esc(value)}</td></tr>`).join('')}</tbody></table></div></details>`;
}
function dateOrRaw(value){return /^\d{4}-\d{2}-\d{2}/.test(String(value))?dateLabel(value):String(value);}
function historyMarkup(item){
  if(!item.history?.length)return '';
  const actions={import:'Importação da planilha',create:'Justificativa criada',update:'Justificativa atualizada',cancel:'Registro cancelado',review_folga:'Conferência de troca de folga',review_bh:'Conferência de banco de horas',fill_observation:'Observação preenchida pelo motivo',review_classification:'Conferência dos motivos da planilha'};
  return `<details class="history-details"><summary>Histórico de alterações (${item.history.length})</summary><div class="timeline">${item.history.map(entry=>{
    const before=entry.before_json?JSON.parse(entry.before_json):{};const after=entry.after_json?JSON.parse(entry.after_json):{};const changes=[];
    if(['update','cancel','review_folga','review_bh','fill_observation','review_classification'].includes(entry.action))for(const [key,label] of Object.entries(fieldLabels))if(JSON.stringify(before[key])!==JSON.stringify(after[key])){
      let display=value=>key==='event_date'?dateLabel(value):key==='status'?(statusLabels[value]||value):key==='reasons'?(value||[]).map(reasonLabel).join(', '):key==='sector_id'?(state.options.sectors.find(sector=>sector.id===value)?.name||value):(value||'Em branco');
      changes.push(`<li><strong>${label}:</strong> ${esc(display(before[key]))} para ${esc(display(after[key]))}</li>`);
    }
    for(const adjustment of after.migration_adjustments||[])changes.push(`<li>${esc(adjustment)}</li>`);
    if(after.classification_note)changes.push(`<li>${esc(after.classification_note)}</li>`);
    return `<article><strong>${esc(actions[entry.action]||entry.action)}</strong><p>${esc(entry.author||(entry.action==='import'?'Migração inicial':'Atualização solicitada'))} em ${esc(timeLabel(entry.created_at))}</p>${changes.length?'<ul>'+changes.join('')+'</ul>':''}</article>`;
  }).join('')}</div></details>`;
}
async function openRecord(id=null){
  try{
    const item=id?await api('api/records/'+id):null;
    state.record=item;
    if(!item&&!canCreate())throw new Error('Seu acesso não permite cadastrar justificativas.');
    const readOnly=(!canEdit()&&!!item)||item?.status==='cancelled';
    $('record-form').reset();errorAt('record-error','');
    $('record-title').textContent=item?`Justificativa #${item.id}`:'Nova justificativa';
    $('record-kicker').textContent=item?.status==='cancelled'?'REGISTRO CANCELADO':'JUSTIFICATIVA DE PONTO';
    $('record-date').value=item?(item.event_date||''):automaticDate();
    $('record-date-hint').hidden=canEdit();$('record-date-hint').textContent=item?'Alteração de data somente pelo administrador.':'Data automática. Alteração somente pelo administrador.';
    $('record-sector').value=item?.sector_id||(!canEdit()?state.user.sector_id:'');$('record-employee').value=item?.employee_name||'';$('record-supervisor').value=item?.supervisor||'';
    const blankLegacy=item?.source_row_id&&item.observation==='null';
    $('record-observation').value=blankLegacy&&!readOnly?'':item?.observation||'';
    $('observation-hint').textContent=blankLegacy?'A observação original estava vazia e recebeu o texto null na migração. Preencha para salvar uma alteração.':'Preenchimento obrigatório.';
    $('record-status').value=canEdit()&&item&&isPending(item.status)?'reviewed':item&&item.status!=='cancelled'?item.status:'registered';$('record-review-note').value=item?.review_note||'';
    document.querySelectorAll('#record-reasons input').forEach(input=>input.checked=!!item?.reasons.includes(input.value));
    $('record-flags').hidden=!item?.review_flags.length&&item?.status!=='cancelled';
    $('record-flags').innerHTML=item?.status==='cancelled'?`<strong>Justificativa cancelada</strong>${esc(item.cancellation_note)}`:item?.review_flags.length?'<strong>Conferir antes de concluir</strong><ul>'+item.review_flags.map(flag=>'<li>'+esc(flag)+'</li>').join('')+'</ul>':'';
    $('record-source').innerHTML=item&&canEdit()?sourceMarkup(item):'';$('record-history').innerHTML=item&&canEdit()?historyMarkup(item):'';
    document.querySelectorAll('#record-form input,#record-form select,#record-form textarea').forEach(input=>input.disabled=readOnly);
    if(!canEdit()){$('record-date').disabled=true;$('record-sector').disabled=true;$('record-status').disabled=true;}
    $('record-permission-hint').hidden=canEdit();$('record-permission-hint').textContent=state.user.role==='reader'?'Acesso somente para consulta. Alterações e conferências são realizadas pelo administrador.':item?'Alterações e cancelamentos são realizados pelo administrador.':'Após salvar, alterações e cancelamentos são realizados pelo administrador.';
    $('save-record').hidden=readOnly;$('cancel-record').hidden=readOnly||!item;
    requiredFields();$('record-dialog').showModal();
  }catch(error){toast(error.message,true);}
}
function requiredFields(){const status=$('record-status').value;const complete=['registered','reviewed'].includes(status);for(const id of ['record-date','record-employee','record-supervisor'])$(id).required=complete;$('review-note-field').hidden=!canEdit()||(!state.record&&status!=='reviewed');$('record-review-note').required=false;$('save-record').textContent=canEdit()&&state.record&&isPending(state.record.status)&&status==='reviewed'?'Confirmar conferência':'Salvar justificativa';}
function openPassword(){$('password-form').reset();errorAt('password-error','');$('password-close').hidden=false;$('password-intro').textContent='Use de 12 a 128 caracteres na nova senha.';$('password-dialog').showModal();}
function updateSuggestions(item){
  for(const [field,target] of [['employee_name','employees'],['supervisor','supervisors']]){
    const value=item[field];if(!value||state.options[target].includes(value))continue;
    state.options[target].push(value);state.options[target].sort((a,b)=>a.localeCompare(b,'pt-BR'));
    const list=$(target==='employees'?'employee-options':'supervisor-options');list.innerHTML=state.options[target].map(name=>`<option value="${esc(name)}"></option>`).join('');
  }
}
function renderUsers(){
  $('users-body').innerHTML=state.users.map(user=>`<tr><td class="person-name">${esc(user.display_name)}</td><td>${esc(user.username)}</td><td>${esc(user.role==='editor'?(user.sector_name||'Setor não definido'):roleLabels[user.role])}</td><td><span class="status-pill ${user.active?'':'cancelled'}">${user.active?'Ativo':'Desativado'}</span></td><td><button class="text-button" data-user-id="${user.id}">Editar acesso</button></td></tr>`).join('');
}
function openUser(id=null){
  const user=state.users.find(item=>item.id===id);state.userEdit=user||null;$('user-form').reset();errorAt('user-error','');
  $('user-dialog-title').textContent=user?'Editar acesso':'Novo usuário';$('user-name').value=user?.display_name||'';$('user-name').disabled=!!user;$('user-username').value=user?.username||'';$('user-username').disabled=!!user;$('user-role').value=user?(user.role==='editor'?(user.sector_id?'sector:'+user.sector_id:''):user.role):'';$('user-active').checked=user?user.active:true;$('user-active').disabled=!user;$('user-password').required=!user;$('user-password-hint').textContent=user?'Deixe em branco para manter a senha. Nova senha de 12 a 128 caracteres.':'De 12 a 128 caracteres.';$('user-dialog').showModal();
}
async function reportPrint(){
  const button=$('print-records');button.disabled=true;
  try{
    const params=queryParams();params.set('page_size','100');let all=[],page=1,total=1;
    while(all.length<total){params.set('page',page++);const data=await api('api/records?'+params);all.push(...data.items);total=data.total;if(!data.items.length)break;}
    const filterText=[...document.querySelectorAll('#filter-panel select')].filter(select=>select.value).map(select=>select.selectedOptions[0].textContent);
    if($('filter-query').value)filterText.push('Busca: '+$('filter-query').value);
    if($('filter-from').value)filterText.push('De '+dateLabel($('filter-from').value));if($('filter-to').value)filterText.push('Até '+dateLabel($('filter-to').value));if(state.view==='review')filterText.push('Aguardando conferência');
    $('print-area').innerHTML=`<img class="report-logo" src="static/hospital-logo-blue.png" alt="Hospital San Gennaro"><h1>HSG Ponto — Justificativas de ponto</h1><p>${number(all.length)} registros. Emitido em ${esc(new Intl.DateTimeFormat('pt-BR',{dateStyle:'short',timeStyle:'short',timeZone:'America/Sao_Paulo'}).format(new Date()))}.</p><p>${esc(filterText.join('. ')||'Todos os registros ativos.')}</p><table><thead><tr><th>Data</th><th>Colaborador</th><th>Setor</th><th>Motivo</th><th>Observação</th><th>Responsável</th><th>Situação</th></tr></thead><tbody>${all.map(item=>`<tr><td>${esc(dateLabel(item.event_date))}</td><td>${esc(item.employee_name||'Não informado')}</td><td>${esc(item.sector)}</td><td>${esc(item.reasons.map(reasonLabel).join(', '))}</td><td>${esc(item.observation)}</td><td>${esc(item.supervisor||'Não informado')}</td><td>${statusLabels[item.status]}</td></tr>`).join('')}</tbody></table>`;
    window.print();
  }catch(error){toast(error.message,true);}finally{button.disabled=false;}
}
async function exportRecords(){
  const button=$('export-records');button.disabled=true;
  try{
    const response=await requestApi('api/export?'+queryParams());
    const url=URL.createObjectURL(await response.blob());
    const download=document.createElement('a');download.href=url;download.download='justificativas-hsg.csv';
    document.body.appendChild(download);download.click();download.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(error){toast(error.message,true);}finally{button.disabled=false;}
}
function bind(){
  for(const activityEvent of ['pointerdown','keydown','input','wheel','touchstart'])document.addEventListener(activityEvent,event=>{if(event.isTrusted!==false)noteActivity();},{passive:true});
  setInterval(checkIdleSession,5000);
  document.addEventListener('input',()=>{lastInputAt=performance.now();},{capture:true,passive:true});
  $('record-dialog').addEventListener('close',()=>{if(skipRecordCloseRefresh){skipRecordCloseRefresh=false;return;}if(!refreshPromise&&!document.querySelector('dialog[open]'))refreshData().catch(error=>toast(error.message,true));});
  window.addEventListener('focus',refreshAutomatically);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshAutomatically();});
  window.addEventListener('pageshow',event=>{if(event.persisted)refreshAutomatically();});
  window.addEventListener('hashchange',()=>{if(state.user)setView(location.hash.slice(1));});
  setInterval(refreshAutomatically,15000);
  document.querySelectorAll('[data-view]').forEach(button=>button.addEventListener('click',()=>setView(button.dataset.view)));
  document.querySelectorAll('[data-close]').forEach(button=>button.addEventListener('click',()=>$(button.dataset.close).close()));
  $('login-form').addEventListener('submit',async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;errorAt('login-error','');try{const data=await api('api/login',{method:'POST',body:JSON.stringify({username:$('login-username').value,password:$('login-password').value})});state.user=data.user;state.csrf=data.csrf;state.accessToken=data.access_token;sessionIdleMilliseconds=(data.idle_timeout_seconds||1800)*1000;noteActivity();$('login-password').value='';await ready();}catch(error){errorAt('login-error',error.message);}finally{button.disabled=false;}});
  $('logout').addEventListener('click',async()=>{try{const result=await api('api/logout',{method:'POST'});state.csrf=result.csrf;}catch{toast('A sessão local foi encerrada. A conexão com o servidor está indisponível.',true);}finally{showLogin();}});
  $('password-open').addEventListener('click',()=>openPassword());
  $('password-form').addEventListener('submit',async event=>{event.preventDefault();errorAt('password-error','');if($('new-password').value!==$('confirm-password').value){errorAt('password-error','As novas senhas não coincidem.');return;}const button=event.submitter;button.disabled=true;try{await api('api/password',{method:'POST',body:JSON.stringify({current_password:$('current-password').value,new_password:$('new-password').value})});$('password-dialog').close();toast('Senha alterada.');await ready();}catch(error){errorAt('password-error',error.message);}finally{button.disabled=false;}});
  let debounce;const filterChanged=event=>{clearTimeout(debounce);state.page=1;++state.load;viewController?.abort();if(event.isComposing)return;debounce=setTimeout(()=>refreshData().catch(error=>toast(error.message,true)),event.currentTarget.id==='filter-query'?650:0);};
  for(const id of ['filter-query','filter-sector','filter-reason','filter-from','filter-to','filter-status'])$(id).addEventListener(id==='filter-query'?'input':'change',filterChanged);
  $('filter-query').addEventListener('compositionend',filterChanged);
  $('clear-filters').addEventListener('click',()=>{for(const id of ['filter-query','filter-sector','filter-reason','filter-from','filter-to','filter-status'])$(id).value='';if(!canViewAll())$('filter-sector').value=String(state.user.sector_id);state.page=1;refreshData().catch(error=>toast(error.message,true));});
  $('review-shortcut').addEventListener('click',()=>setView('review'));
  $('sector-chart').addEventListener('click',event=>{const button=event.target.closest('[data-sector-name]');if(button){$('filter-sector').value=state.options.sectors.find(item=>item.name===button.dataset.sectorName)?.id||'';setView('records');}});
  $('reason-chart').addEventListener('click',event=>{const button=event.target.closest('[data-reason]');if(button){$('filter-reason').value=button.dataset.reason;setView('records');}});
  $('new-record').addEventListener('click',()=>openRecord());$('records-body').addEventListener('click',event=>{const button=event.target.closest('[data-record-id]');if(button)openRecord(Number(button.dataset.recordId));});
  $('page-size').addEventListener('change',()=>{state.page=1;refreshData().catch(error=>toast(error.message,true));});
  $('previous-page').addEventListener('click',()=>{state.page--;refreshData().catch(error=>toast(error.message,true));});$('next-page').addEventListener('click',()=>{state.page++;refreshData().catch(error=>toast(error.message,true));});
  $('refresh-records').addEventListener('click',()=>refreshData().catch(error=>toast(error.message,true)));$('export-records').addEventListener('click',exportRecords);$('print-records').addEventListener('click',reportPrint);
  $('record-status').addEventListener('change',requiredFields);
  $('record-form').addEventListener('submit',async event=>{
    event.preventDefault();errorAt('record-error','');const button=event.submitter;button.disabled=true;
    const data={event_date:$('record-date').value||null,sector_id:Number($('record-sector').value),employee_name:$('record-employee').value,observation:$('record-observation').value,supervisor:$('record-supervisor').value,reasons:[...document.querySelectorAll('#record-reasons input:checked')].map(input=>input.value),status:$('record-status').value,review_note:$('record-review-note').value};
    if(state.record)data.version=state.record.version;
    try{const saved=await api(state.record?'api/records/'+state.record.id:'api/records',{method:state.record?'PUT':'POST',body:JSON.stringify(data)});closeSavedRecord();toast('Justificativa salva.');updateSuggestions(saved);await refreshData();}catch(error){errorAt('record-error',error.message);}finally{button.disabled=false;}
  });
  $('cancel-record').addEventListener('click',()=>{$('cancel-form').reset();errorAt('cancel-error','');$('cancel-dialog').showModal();});
  $('cancel-form').addEventListener('submit',async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;errorAt('cancel-error','');try{await api('api/records/'+state.record.id+'/cancel',{method:'POST',body:JSON.stringify({note:$('cancel-note').value,version:state.record.version})});$('cancel-dialog').close();closeSavedRecord();toast('Justificativa cancelada.');await refreshData();}catch(error){errorAt('cancel-error',error.message);}finally{button.disabled=false;}});
  $('new-user').addEventListener('click',()=>openUser());$('users-body').addEventListener('click',event=>{const button=event.target.closest('[data-user-id]');if(button)openUser(Number(button.dataset.userId));});
  $('user-form').addEventListener('submit',async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;errorAt('user-error','');try{const profile=$('user-role').value;const data={display_name:$('user-name').value,username:$('user-username').value,role:profile.startsWith('sector:')?'editor':profile,sector_id:profile.startsWith('sector:')?Number(profile.slice(7)):null,password:$('user-password').value,active:$('user-active').checked};await api(state.userEdit?'api/users/'+state.userEdit.id:'api/users',{method:state.userEdit?'PUT':'POST',body:JSON.stringify(data)});$('user-dialog').close();toast('Acesso salvo.');await refreshData();}catch(error){errorAt('user-error',error.message);}finally{button.disabled=false;}});
}
async function start(){bind();try{const data=await api('api/session');state.csrf=data.csrf;state.user=data.user;if(state.user)await ready();else showLogin();}catch(error){$('initial-loading').textContent='Não foi possível conectar ao sistema. Atualize a página ou contate a TI.';toast(error.message,true);}}
start();
