'use strict';
const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state = {token:'',ai:{},papers:[],collections:[],basket:new Map(),current:null,mode:'random',
  entrance:'chance',ordering:'random',ideaDirection:'similar',paperDirection:'near',
  ideaText:'',seedKey:'',distanceMin:.8,distanceMax:2,tail:5,
  excluded:[],feedback:{},jobs:new Set(),external:[],page:'discovery',
  batchCorpusId:'',batchCorpusName:'',batchCorpusKeys:[]};
function notice(text,error=false){const n=$('#notice');n.textContent=text;n.classList.toggle('error',error);n.hidden=!text;}
async function api(path, body, method){const response=await fetch('/api'+path,{method:method||(body===undefined?'GET':'POST'),headers:{'Content-Type':'application/json','X-Paper-Token':state.token},...(body!==undefined?{body:JSON.stringify(body)}:{})});let data;try{data=await response.json()}catch{throw Error('服务器没有返回有效数据，请查看启动窗口。')}if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));return data;}
function action(fn){return async event=>{try{await fn(event)}catch(error){notice(error.message,true)}}}
function empty(text){return `<div class="empty">${esc(text)}</div>`}
function intro(kicker,title,description){return `<section class="page-intro"><div><p class="eyebrow">${esc(kicker)}</p><h1>${esc(title)}</h1><p>${esc(description)}</p></div></section>`}
function collectionOptions(){const byKey=new Map(state.collections.map(c=>[c.key,c]));return '<option value="">全部 Zotero 合集</option>'+state.collections.map(c=>{let parent=byKey.get(c.parentCollection),depth=0,seen=new Set([c.key]);while(parent&&!seen.has(parent.key)){seen.add(parent.key);depth++;parent=byKey.get(parent.parentCollection)}return `<option value="${esc(c.key)}">${esc('　'.repeat(Math.min(depth,4))+c.name)}</option>`}).join('')}
function card(p){return `<article class="paper-card" data-key="${esc(p.key)}"><div class="meta"><span>${esc(p.year||'年份未提供')} · ${esc(p.journal||p.item_type||'Zotero 文献')}</span><span>↗</span></div><h3>${esc(p.title)}</h3><div class="authors">${esc((p.authors||[]).slice(0,3).join(' / ')||'作者未提供')}</div>${p.abstract?`<p class="abstract">${esc(p.abstract)}</p>`:''}${p.distance!==undefined?`<p class="coverage">余弦距离 ${Number(p.distance).toFixed(3)}</p>`:''}<div class="card-actions"><button data-open="${esc(p.key)}">探索这篇 →</button><a class="link-button" href="${esc(p.zotero_uri||'zotero://select/library/items/'+p.key)}">Zotero 原文</a><button class="add" data-add="${esc(p.key)}">${state.basket.has(p.key)?'✓ 已加入':'+ 加入速刷'}</button></div></article>`}
function bindCards(root=document){$$('[data-open]',root).forEach(b=>b.onclick=action(()=>openPaper(b.dataset.open)));$$('[data-add]',root).forEach(b=>b.onclick=action(async()=>{const p=state.papers.find(x=>x.key===b.dataset.add)||state.current;if(p&&p.key===b.dataset.add)addBasket(p);else addBasket((await api('/papers/'+b.dataset.add)).paper);b.textContent='✓ 已加入'}));}
function addBasket(p){state.basket.set(p.key,p);$('#basket-count').textContent=state.basket.size;notice(`已加入速刷集合，共 ${state.basket.size} 篇。`)}
async function loadLibrary(refresh=false){const [lib,cols]=await Promise.all([api('/library?limit=2000'+(refresh?'&refresh=true':'')),api('/collections')]);state.papers=lib.items;state.collections=cols.collections;return lib}
function changePage(page){state.page=page;$$('nav a').forEach(a=>a.classList.toggle('active',a.dataset.page===page));const names={discovery:'发现',explorer:'论文探索',batch:'批量速刷',discoveries:'我的发现',journals:'期刊动态',bridges:'跨界假设',settings:'设置',corpora:'研究集合'};$('#breadcrumb').textContent='探索空间 / '+(names[page]||'发现');}
function hashQuery(){const raw=(location.hash||'').slice(1);const q=raw.split('?')[1]||'';return new URLSearchParams(q);}
function setHashQuery(params){const raw=(location.hash||'#discovery').slice(1).split('?')[0];const query=params.toString();const next='#'+raw+(query?'?'+query:'');if(location.hash!==next)history.replaceState(null,'',next);}
async function renderPage(page){
  if(page==='explorer')return renderExplorer();
  if(page==='batch')return renderBatch();
  if(page==='discoveries')return renderDiscoveries();
  if(page==='bridges')return renderBridges();
  if(page==='journals')return renderJournals();
  if(page==='settings')return renderSettings();
  if(page==='corpora')return renderCorpusStudio();
  return renderDiscovery();
}
// `app-ready` counts finished renders. A test waits for it to change rather
// than for an element, which would be the element it is about to assert on.
// `app-page` names the page, so a test can wait for the right one.
// For diagnosis: the boot sequence catches a rendering error and
// replaces the page with a message that hides it. This lets the browser
// be asked what actually failed.
window.__renderPage=renderPage;

async function route(){
  const page=(location.hash||'#discovery').slice(1).split('/')[0].split('?')[0];
  changePage(page);notice('');
  document.documentElement.dataset.appPage=page;
  await renderPage(page);
  document.documentElement.dataset.appReady=String((Number(document.documentElement.dataset.appReady)||0)+1);
}
async function renderSettings(){
  const data=await api('/settings');
  const sourceName={env:'环境变量',settings:'本页设置',default:'默认值'};
  const group=group=>`<section class="box settings-group"><h2>${esc(group.name)}</h2>${group.fields.map(field=>{
    const id='set-'+field.key.replace(/\./g,'-');
    let control;
    if(field.kind==='bool')control=`<label class="check"><input type="checkbox" id="${id}" data-setting="${esc(field.key)}" ${field.value?'checked':''}> 开启</label>`;
    else if(field.kind==='secret')control=`<input type="password" id="${id}" data-setting="${esc(field.key)}" autocomplete="new-password" placeholder="${field.is_set?'已设置（留空则不改动）':'未设置'}">`;
    else control=`<input type="text" id="${id}" data-setting="${esc(field.key)}" value="${esc(field.value)}" placeholder="${esc(field.placeholder||'')}">`;
    return `<div class="setting-row"><div class="setting-label"><label for="${id}">${esc(field.label)}</label><span class="tiny-tag">${esc(sourceName[field.source]||field.source)}${field.live?'':' · 需重启'}</span></div><div class="setting-input">${control}${field.help?`<p class="helper">${esc(field.help)}</p>`:''}<p class="helper mono">${esc(field.env)}</p></div></div>`;
  }).join('')}</section>`;
  $('#content').innerHTML=intro('SETTINGS','设置','这些是工具运行需要知道的东西。每个值后面写着它现在是从哪来的——环境变量、这一页，还是默认值。')
    +`<p class="helper">设置在 <span class="mono">${esc(data.path)}</span>${data.exists?'':'（还没有这个文件，保存后才会创建）'}。环境变量优先于这一页，所以命令行上临时指定的值不会被这里覆盖。</p>`
    // The provider picker comes first because it is the common case: choosing a
    // service fills the two boxes below, instead of asking someone to look up a
    // base URL. Everything it fills stays editable.
    +`<section class="box settings-group"><h2>接自己的 AI 服务</h2>
      <p class="helper">工具默认借用 DeepSeek Harness 的凭据。没有装 DSH 的话，在这里填一个兼容 OpenAI 接口的服务即可，凭证只存在本机的 <span class="mono">config.json</span>。</p>
      <div class="provider-row"><div class="setting-label"><label for="provider-pick">常用服务</label></div><div class="setting-input">
        <select id="provider-pick"><option value="">— 选择一个来预填下面两项 —</option>${(data.providers||[]).map(p=>`<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('')}</select>
        <p class="helper" id="provider-note"></p>
      </div></div>
    </section>`
    +data.groups.map(group).join('')
    +`<section class="box"><div class="actions"><button id="save-settings" class="primary">保存设置</button><button id="test-settings" class="secondary">测试 AI 连接</button><button id="fetch-models" class="secondary">读取模型列表</button><button id="probe-context" class="secondary">测量可用输入长度</button><button id="reload-settings" class="link-button">放弃改动</button></div><p class="helper" id="settings-status"></p><div id="model-list"></div><div id="probe-result"></div></section>`
    // Index maintenance lives here rather than on the home page: it is
    // something you come and do, not something to start an exploration with.
    +`<section class="box recover-card" id="recover-card">
      <div><span class="section-kicker">IN ZOTERO</span><h2>找回写进 Zotero 的报告</h2>
      <p class="helper">报告会写进你的文献库，每条笔记里带着一个标记。如果本地的记录丢了（比如换了机器），可以在这里按标记找回它们。这一步只读，不改任何东西。</p>
      <p class="helper" id="recover-note">还没有查。</p></div>
      <div class="actions"><button id="recover-run" class="secondary">查一遍 Zotero</button></div>
    </section>`
    +`<section class="box index-card" id="index-card"><div><span class="section-kicker">SEMANTIC INDEX</span><h2>语义索引</h2><p class="helper" id="index-info">正在读取索引状态…</p></div><div class="actions"><button id="index-update" class="secondary">更新索引</button><button id="index-rebuild" class="link-button">整库重建（很慢）</button></div></section>`;
  $('#save-settings').onclick=action(async()=>{
    const values={};
    $$('[data-setting]').forEach(input=>{
      const key=input.dataset.setting;
      if(input.type==='checkbox')values[key]=input.checked;
      else values[key]=input.value;
    });
    const result=await api('/settings',{values});
    $('#settings-status').textContent=result.note;
    notice(result.note);
    if(result.needs_restart.length)notice(result.note+'（'+result.needs_restart.length+' 项需重启）');
    await renderSettings();
  });
  // The resolved request URL, shown under the base-URL box. The path rule has
  // to guess (see `_endpoint`), and this is what makes the guess checkable.
  const baseInput=$('[data-setting="ai.base_url"]');
  const preview=document.createElement('p');
  preview.className='helper mono';
  preview.id='endpoint-preview';
  if(baseInput){
    baseInput.parentNode.insertBefore(preview,baseInput.nextSibling);
    const showPreview=async()=>{
      const value=baseInput.value.trim();
      if(!value){preview.textContent='';return;}
      try{
        const result=await api('/settings/preview',{base_url:value});
        preview.textContent=result.ok?('实际会请求：'+result.endpoint):(result.message||'');
        preview.classList.toggle('error',!result.ok);
      }catch(error){preview.textContent='';}
    };
    baseInput.addEventListener('change',action(showPreview));
    baseInput.addEventListener('blur',action(showPreview));
    if(baseInput.value)await showPreview();
  }
  // Choosing a service fills the base URL and, when the service has one obvious
  // default, the model name. Both stay editable: this is a shortcut for looking
  // a URL up, not a mode that locks the fields.
  const pick=$('#provider-pick');
  if(pick)pick.onchange=action(async()=>{
    const chosen=(data.providers||[]).find(p=>p.id===pick.value);
    if(!chosen)return;
    const base=$('[data-setting="ai.base_url"]'),model=$('[data-setting="ai.model"]');
    // A value the user typed is not overwritten. Re-picking a provider is a way
    // to see what to fill in, not a way to lose what is already there.
    if(chosen.path&&base&&(!base.value||base.dataset.prefilled==='1')){
      base.value=chosen.path;base.dataset.prefilled='1';
    }
    if(chosen.model&&model&&(!model.value||model.dataset.prefilled==='1')){
      model.value=chosen.model;model.dataset.prefilled='1';
    }
    $('#provider-note').textContent=chosen.note||'';
    const value=base?base.value.trim():'';
    if(value){
      const result=await api('/settings/preview',{base_url:value});
      preview.textContent=result.ok?('实际会请求：'+result.endpoint):(result.message||'');
      preview.classList.toggle('error',!result.ok);
    }
  });
  const models=$('#fetch-models');
  if(models)models.onclick=()=>{
    const box=$('#model-list');
    box.innerHTML='<p class="helper">正在读取…</p>';
    // Not routed through `action`: a gateway that never answers must leave the
    // button usable again, and the shared error handler would only put a notice
    // at the top of the page while this box kept saying "正在读取…" forever.
    $('#fetch-models').disabled=true;
    api('/settings/models').then(result=>{
      if(!result.ok||!(result.models||[]).length){
        // An empty list is "could not ask", not "no models": several compatible
        // gateways have no /models route. Saying which it is matters, because
        // the fix is different.
        box.innerHTML=`<p class="helper">${esc(result.message||'没读到模型列表。')}</p>`;
        return;
      }
      box.innerHTML='<p class="helper">点一个填进「模型」框：</p><p class="model-chips">'
        +result.models.map(m=>`<button class="chip" data-model="${esc(m)}">${esc(m)}</button>`).join('')
        +'</p>';
      $$('[data-model]',box).forEach(button=>button.onclick=()=>{
        const target=$('[data-setting="ai.model"]');
        if(target)target.value=button.dataset.model;
        notice('已填入模型名：'+button.dataset.model);
      });
    }).catch(error=>{
      box.innerHTML=`<p class="helper">读取失败：${esc(error.message)}。不影响调用，可以直接手填模型名。</p>`;
    }).finally(()=>{$('#fetch-models').disabled=false;});
  };
  // How much input the service actually accepts. Worth a separate button from
  // "test connection": that one proves the address and key work, this one
  // measures a quantity, and it costs real calls to measure.
  // Measures how many characters this service accepts in one request. Separate
  // from "test connection": that one checks the address and key work, this one
  // measures a length, and measuring costs a few real calls.
  const probe=$('#probe-context');
  if(probe)probe.onclick=()=>{
    const box=$('#probe-result');
    // Say what it costs before spending it. Five trial requests send roughly
    // 250,000 characters in total, which is not free on a paid account.
    if(!confirm('这会真的发送几次很长的请求（合计约 25 万字符），按你自己的服务计费。要继续吗？'))return;
    box.innerHTML='<p class="helper">正在测量……每次都要等一个完整回应，可能需要一两分钟。</p>';
    probe.disabled=true;
    api('/settings/probe',{}).then(result=>{
      const rows=(result.tried||[]).map(r=>{
        const label={ok:'完整读入',truncated:'中间被截断',unreadable:'没读到标记',error:'请求被拒绝'}[r.outcome]||r.outcome;
        return `<tr><td>${Number(r.chars).toLocaleString()}</td><td>${esc(label)}</td>`
          +`<td>${(r.seen||[]).join(' ')}${r.detail?'<br><small>'+esc(r.detail)+'</small>':''}</td></tr>`;
      }).join('');
      box.innerHTML=`<p class="helper">${esc(result.message||'')}</p>`
        +(rows?`<table class="probe-table"><tr><th>发送字符数</th><th>结果</th><th>读到的标记</th></tr>${rows}</table>`:'')
        +(result.cost_note?`<p class="helper">${esc(result.cost_note)}</p>`:'');
      if(result.ok&&result.detected){
        // Offer to apply it rather than doing so silently: the measured number
        // holds under today's conditions, not for all time, and the reader
        // should see what is being set before it is set.
        const apply=document.createElement('button');
        apply.className='secondary';
        apply.textContent=`把上限设为 ${Math.floor(result.detected*0.9).toLocaleString()}`;
        apply.onclick=()=>{
          const input=$('[data-setting="limits.input_chars"]');
          if(input)input.value=Math.floor(result.detected*0.9);
          notice('已填入上限，记得点「保存设置」才生效。');
        };
        box.appendChild(apply);
      }
    }).catch(error=>{
      box.innerHTML=`<p class="helper">测量失败：${esc(error.message)}</p>`;
    }).finally(()=>{probe.disabled=false;});
  };
  $('#test-settings').onclick=action(async()=>{
    const status=$('#settings-status');status.textContent='正在测试…';
    const result=await api('/settings/test',{});
    status.textContent=result.message;
    notice(result.message,!result.ok);
  });
  bindIndexCard();
  $('#reload-settings').onclick=action(renderSettings);
}
async function renderCorpusStudio(){
  const host=$('#content');
  host.innerHTML=intro('CORPUS STUDIO','研究集合','一次组装好的材料，可以交给任何功能。这里是管理它们的地方。')+'<div id="studio-body"><p class="loading"><span class="spinner"></span>正在读取…</p></div>';
  const body=$('#studio-body');
  const render=async()=>{
    const list=(await api('/corpora')).corpora||[];
    if(!list.length){
      body.innerHTML='<section class="box"><p class="helper">还没有研究集合。抽卡时用「材料范围」选一组材料，或在论文探索、批量速刷里保存一份。</p></section>';
      return;
    }
    body.innerHTML='<div class="studio-layout"><section class="box"><h2>全部研究集合</h2><div id="studio-list" class="studio-list"></div></section><section class="box" id="studio-detail"><p class="helper">左边选一个集合。</p></section></div>';
    const listHost=body.querySelector('#studio-list');
    listHost.innerHTML=list.map(row=>`<button type="button" class="studio-item" data-corpus="${esc(row.corpus_id||row.id)}">
        <span class="studio-item-name">${esc(row.name||'未命名')}</span>
        <span class="studio-item-meta">${row.member_count||0} 篇 · ${esc(row.membership_mode||'live')} · v${row.corpus_version||1}</span>
        <span class="studio-item-desc">${esc((row.description||'').slice(0,60))}</span>
      </button>`).join('');
    listHost.querySelectorAll('[data-corpus]').forEach(button=>button.onclick=action(()=>showCorpusDetail(button.dataset.corpus,render)));
  };
  const showCorpusDetail=async(id,reload)=>{
    const detail=body.querySelector('#studio-detail');
    detail.innerHTML='<p class="loading"><span class="spinner"></span>正在读取…</p>';
    let d;
    try{ d=await api('/corpora/'+id+'/detail'); }
    catch(error){ detail.innerHTML=`<p class="picker-warning">${esc(error.message)}</p>`; return; }
    const avail=d.availability||{};
    const sourceRows=Object.entries(d.by_source||{}).map(([label,slot])=>`<tr><td>${esc(label)}</td><td>${slot.members||0}</td><td>${slot.unique||0}</td></tr>`).join('');
    const versions=(d.versions||[]).map(v=>`<tr><td>v${v.version}</td><td>${esc(String(v.previous_fingerprint||'').slice(0,8)||'（新建）')}</td><td>${esc(String(v.fingerprint||'').slice(0,8))}</td><td>${esc(String(v.created||'').slice(0,19).replace('T',' '))}</td></tr>`).join('');
    const capRows=Object.entries(avail).filter(([name])=>!CAPABILITY_HIDDEN.includes(name)).map(([name,slot])=>`<tr><td>${esc(capabilityLabel(name))}</td><td>${slot.available!==undefined?slot.available:slot.yes}</td><td>${slot.unavailable!==undefined?slot.unavailable:slot.no}</td><td>${slot.unknown||0}</td></tr>`).join('');
    detail.innerHTML=`<div class="studio-detail">
      <div class="studio-detail-head"><h2>${esc(d.name)}</h2><span class="tiny-tag">${esc(d.membership_mode)} · v${d.corpus_version} · ${d.member_count} 篇</span></div>
      <p class="helper">${esc(d.description||'（没有说明）')}</p>
      <div class="studio-actions">
        <button id="studio-edit" class="secondary">改名与说明</button>
        <button id="studio-refresh" class="primary" ${d.membership_mode==='live'?'':'disabled'}>刷新</button>
        <button id="studio-compare" class="secondary">与另一个集合比较</button>
        <button id="studio-delete" class="link-button">删除</button>
      </div>
      <div class="studio-edit-host"></div>
      <div class="studio-grid">
        <div><h3>来源贡献</h3><table class="matrix-table"><thead><tr><th>来源</th><th>成员</th><th>独有</th></tr></thead><tbody>${sourceRows||'<tr><td colspan="3">没有来源记录。</td></tr>'}</tbody></table></div>
        <div><h3>材料完整度</h3><table class="matrix-table"><thead><tr><th>能力</th><th>有</th><th>没有</th><th>未知</th></tr></thead><tbody>${capRows||'<tr><td colspan="4">没有记录。</td></tr>'}</tbody></table></div>
      </div>
      <details><summary>版本变化（${(d.versions||[]).length} 次）</summary><table class="matrix-table"><thead><tr><th>版本</th><th>旧指纹</th><th>新指纹</th><th>时间</th></tr></thead><tbody>${versions||'<tr><td colspan="4">还没有刷新过。</td></tr>'}</tbody></table></details>
      <details><summary>筛选条件</summary><pre class="mono">${esc(JSON.stringify(d.filters||{},null,2))}</pre></details>
    </div>`;
    const refresh=async()=>{
      const result=await api('/corpora/'+id+'/refresh',{});
      notice(result.message||'已刷新。');
      await reload();
    };
    detail.querySelector('#studio-refresh').onclick=action(refresh);
    detail.querySelector('#studio-edit').onclick=action(async()=>{
      // An inline form rather than two native dialogs: the values are
      // shown together, and the description is one field away instead of
      // one dialog away.
      const host=detail.querySelector('.studio-edit-host');
      if(!host)return;
      host.innerHTML=`<div class="studio-edit-form">
          <label class="field">名字<input id="studio-name" type="text" value="${esc(d.name)}"></label>
          <label class="field">说明<input id="studio-description" type="text" value="${esc(d.description||'')}"></label>
          <div class="actions"><button id="studio-save" class="primary">保存</button>
          <button id="studio-cancel" class="link-button">取消</button></div>
        </div>`;
      host.querySelector('#studio-name').focus();
      host.querySelector('#studio-cancel').onclick=()=>{host.innerHTML='';};
      host.querySelector('#studio-save').onclick=action(async()=>{
        const name=host.querySelector('#studio-name').value.trim();
        const description=host.querySelector('#studio-description').value.trim();
        const saved=await api('/corpora/'+id,{name,description},'PATCH');
        notice(saved.note||'已保存。');
        await reload();
      });
    });
    detail.querySelector('#studio-delete').onclick=action(async()=>{
      if(!confirm('删除这个研究集合？文献本身不受影响。'))return;
      await api('/corpora/'+id,{},'DELETE');
      notice('已删除。');
      await reload();
    });
    detail.querySelector('#studio-compare').onclick=action(async()=>{
      const all=(await api('/corpora')).corpora||[];
      const others=all.filter(row=>(row.corpus_id||row.id)!==id);
      if(!others.length){ notice('没有别的集合可以比较。'); return; }
      const choice=prompt('和哪个集合比较？\n'+others.map((row,index)=>`${index+1}. ${row.name}`).join('\n'),'1');
      const index=Number(choice)-1;
      if(!others[index])return;
      const result=await api('/corpora/compare?a='+encodeURIComponent(id)+'&b='+encodeURIComponent(others[index].corpus_id||others[index].id));
      notice(`${result.a.name}（${result.a.count} 篇）与 ${result.b.name}（${result.b.count} 篇）：共有 ${result.shared} 篇，各有 ${result.only_a} / ${result.only_b} 篇。`);
    });
  };
  await render();
}
// What each capability is called, for a person rather than for the API.
// `journal` and `journal_name` are the same fact — whether a venue is
// recorded, and what it is — so the table shows one row for it.
const CAPABILITY_NAMES = {metadata:'题录',abstract:'摘要',vector:'向量',fulltext:'全文',
  year:'年份',item_type:'类型',journal:'刊名',journal_name:'刊名',tags:'标签',authors:'作者'};
// The same fact under two names; the first one carries the count that
// matters and the second is not shown again.
const CAPABILITY_HIDDEN = ['journal_name','abstract_text'];
function capabilityLabel(name){return CAPABILITY_NAMES[name]||name;}
async function renderDiscovery(){$('#content').replaceChildren($('#discovery-template').content.cloneNode(true));$('#today').textContent=new Intl.DateTimeFormat('zh-CN',{month:'long',day:'numeric',weekday:'long'}).format(new Date());$('#library-total').textContent=state.papers.length;$$('[data-entrance]').forEach(b=>b.onclick=()=>{state.entrance=b.dataset.entrance;$$('[data-entrance]').forEach(x=>x.classList.toggle('active',x===b));renderMode();rememberEntrance()});restoreEntrance();
// The history is read before the panel is rendered: the paper entrance
// opens on the last paper drawn, and it cannot know that until the history
// has arrived. Rendering first meant the default seed was empty.
const discoveries=await api('/discoveries');
// One recent encounter, not three: the home page is for starting, and the
// record of what happened belongs in My Discoveries.
const keys=[...new Set(discoveries.history.filter(h=>h.kind==='draw').map(h=>h.paper_key))];// The recent draws are kept, because the paper entrance opens on the last one: "from a paper I have" means the one from five minutes ago.
state.recentKeys=keys.slice(0,5);renderMode();bindRecoverCard();$('#draw').onclick=action(drawPaper);const papers=keys.slice(0,1).map(k=>state.papers.find(p=>p.key===k)).filter(Boolean);$('#recent-papers').innerHTML=papers.length?papers.map(card).join(''):empty('还没有偶遇记录。抽一篇论文，让探索开始。');bindCards($('#recent-papers'));}
async function loadIndexInfo(){const info=$('#index-info');if(!info)return;try{const s=await api('/index/status');if(!s.available){info.textContent='索引状态不可用：'+(s.error||'未知原因');return}const parts=[(s.documents||'?')+' 个文本块','模型 '+(s.model||'?')];if(s.last_update)parts.push('上次更新 '+String(s.last_update).slice(0,19).replace('T',' '));if(s.running)parts.push('有更新正在进行');info.innerHTML=esc(parts.join(' · '))+'<br><span class="coverage">新入库的文献需更新索引后才能被语义检索召回；更新只处理新增与变更的条目。</span>'}catch(e){info.textContent='读取索引状态失败：'+e.message}}
function bindRecoverCard(){
  const button=$('#recover-run');
  const note=$('#recover-note');
  if(!button||!note)return;
  button.onclick=action(async()=>{
    button.disabled=true;
    button.textContent='正在查…';
    note.textContent='正在读 Zotero 里的笔记…';
    try{
      const result=await api('/reports/recoverable');
      note.textContent=result.message||'';
      const unknown=(result.found||[]).filter(row=>!row.known);
      if(unknown.length){
        const list=document.createElement('div');
        list.className='recover-list';
        list.innerHTML=unknown.map(row=>`<div class="recover-row"><span>${esc(row.title||row.note_key)}</span><span class="tiny-tag">${esc(row.report_id)}</span></div>`).join('');
        note.appendChild(list);
      }
    }catch(error){
      note.textContent=error.message;
    }
    button.disabled=false;
    button.textContent='查一遍 Zotero';
  });
}

function bindIndexCard(){loadIndexInfo();const run=async force=>{if(!confirm(force?'整库重建会重新嵌入全部条目，非常慢（可能 20 分钟以上）并消耗嵌入额度。确定继续？':'将更新语义索引（只处理新增与变更的条目）。确定继续？'))return;const r=await api('/index/update',{confirm:true,force});notice('索引更新已开始，进度显示在卡片里。');watchJob(r.job_id,'#index-info','#index-info')};const u=$('#index-update'),b=$('#index-rebuild');if(u)u.onclick=action(()=>run(false));if(b)b.onclick=action(()=>run(true))}
function typePicker(rows, selected){
  if(!rows||!rows.length)return '<p class="helper">这个范围内没有可按类型区分的文献。</p>';
  return `<div class="type-picker">${rows.map(row=>`<label class="type-option">
      <input type="checkbox" data-type="${esc(row.item_type)}" ${selected.includes(row.item_type)?'checked':''}>
      <span class="type-name">${esc(row.label)}</span><span class="type-count">${row.count} 篇</span>
    </label>`).join('')}</div>
    <p class="helper">可多选：勾选多种类型时，在它们的并集里等概率抽取。类型按 Zotero 记录的类型，不是按学科判断的。</p>`;
}

async function loadTypeCounts(collection){
  try{
    const query=collection?('?collection='+encodeURIComponent(collection)):'';
    const value=await api('/item-types'+query);
    state.typeRows=value.types||[];
  }catch(error){state.typeRows=[];}
  return state.typeRows;
}


/* ---------------------------------------------------------- paper picker */

// A searchable replacement for a <select> holding every paper in the library.
// `host` is the element to fill; `options` is {value, label, sub} per item.
function paperPicker(host, options, {value = '', placeholder = '输入标题、作者或年份…', onChange = () => {}} = {}) {
  const chosen = new Map();
  let current = '';

  host.innerHTML = `
    <div class="picker">
      <input class="picker-input" type="search" placeholder="${esc(placeholder)}"
             value="${esc(value)}" role="combobox" aria-expanded="false" aria-autocomplete="list">
      <div class="picker-results" role="listbox" hidden></div>
    </div>
    <p class="picker-status helper"></p>`;

  const input = host.querySelector('.picker-input');
  const results = host.querySelector('.picker-results');
  const status = host.querySelector('.picker-status');

  const render = (list, note) => {
    if (!list.length) {
      results.innerHTML = '<p class="muted picker-empty">没有匹配的文献。</p>';
      results.hidden = false;
      status.textContent = note || '';
      return;
    }
    results.innerHTML = list.map(item => `<button type="button" class="picker-row" role="option"
        data-value="${esc(item.value)}" aria-selected="${item.value === current}">
        <span class="picker-title">${esc(item.label)}</span>
        ${item.sub ? `<span class="picker-sub">${esc(item.sub)}</span>` : ''}
      </button>`).join('');
    results.hidden = false;
    status.textContent = note || '';
    results.querySelectorAll('.picker-row').forEach(row => row.onclick = () => {
      current = row.dataset.value;
      chosen.set(current, true);
      input.value = row.querySelector('.picker-title').textContent;
      results.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      onChange(current);
    });
  };

  const filter = () => {
    const query = input.value.trim().toLowerCase();
    const pool = options.filter(item => {
      if (!query) return true;
      return (item.label + ' ' + (item.sub || '')).toLowerCase().includes(query);
    });
    current = '';
    render(pool.slice(0, 40), pool.length > 40
      ? `匹配 ${pool.length} 篇，显示前 40 篇。` : `匹配 ${pool.length} 篇。`);
  };

  input.addEventListener('input', filter);
  input.addEventListener('focus', () => { input.setAttribute('aria-expanded', 'true'); filter(); });
  input.addEventListener('blur', () => setTimeout(() => { results.hidden = true; input.setAttribute('aria-expanded', 'false'); }, 150));
  input.addEventListener('keydown', event => {
    if (event.key === 'Escape') { results.hidden = true; input.blur(); }
    if (event.key === 'Enter') {
      const first = results.querySelector('.picker-row');
      if (first) { event.preventDefault(); first.click(); }
    }
  });

  // The value is read through this, so the caller never touches the DOM.
  host.getValue = () => current;
  host.setValue = key => { current = key || ''; };
  if (value) { current = value; input.value = value; }
  else {
    filter();
  }
  return host;
}

function paperOptions(papers, currentKey) {
  return papers.map(p => ({
    value: p.key,
    label: p.title || '(无标题)',
    sub: [p.year ? String(p.year) : '', (p.authors || []).slice(0, 2).join('、')].filter(Boolean).join(' · '),
  })).sort((a, b) => a.label.localeCompare(b.label, 'zh'));
}

/* ------------------------------------------------------------- entrances */

// The three ways in. Each one asks the question the user can actually
// answer — whether they have a question yet, and whether they have a paper
// — instead of asking which mechanism they want.
const ENTRANCES = {
  chance: {label: '随手遇见', hint: '在完整候选集中等概率抽取，每篇文献机会相同。'},
  idea: {label: '从一个想法开始', hint: '把你的想法与全库比较，在最近或最远的一小段里随机取一篇。'},
  paper: {label: '从一篇论文开始', hint: '以这篇为种子，在它的语义邻居里随机抽取。'},
};

function materialField(label) {
  // One material picker for all three entrances (ADR-009). It carries
  // scope and filters together: the filters are the collection's rules,
  // and a draw from a collection is a draw from what those rules select.
  return `<label class="field">${esc(label)}<span class="picker-trigger">
      <button type="button" id="draw-range-button" class="link-button">${esc(state.rangeLabel || '全部 Zotero 合集')}</button></span></label>`;
}

function bindMaterialField() {
  const button = $('#draw-range-button');
  if (!button) return;
  button.onclick = () => openCorpusPicker({
    sources: state.rangeSources || [],
    name: state.rangeLabel || '',
    onConfirm: result => {
      // The picker always returns a corpus — saved or temporary — so the
      // range is named by its id. A combination used directly used to
      // leave `rangeCorpusId` empty and the draw fell back to the whole
      // library.
      state.rangeSources = result.corpus ? [{source_type: 'corpus', source_id: result.corpus.corpus_id, label: result.corpus.name}] : [];
      state.rangeCorpusId = result.corpus ? result.corpus.corpus_id : '';
      state.rangeLabel = result.corpus ? result.corpus.name : '全部 Zotero 合集';
      state.rangeKeys = result.keys || [];
      rememberEntrance();
      renderMode();
    },
  });
}

function renderMode() {
  const entrance = state.entrance;
  $$('[data-entrance]').forEach(b => b.classList.toggle('active', b.dataset.entrance === entrance));
  let fields = '';

  if (entrance === 'chance') {
    fields += materialField('材料与筛选');
    fields += `<p class="helper">材料选择器里可以按年份、类型、刊物、关键词筛选；筛选条件属于这份材料，会被记下来。</p>`;
    fields += `<div class="fields-row"><label class="field small">抽取顺序<select id="draw-ordering">
        <option value="random"${state.ordering === 'random' ? ' selected' : ''}>随机</option>
        <option value="forgotten"${state.ordering === 'forgotten' ? ' selected' : ''}>优先没读过的</option>
      </select></label></div>`;
    fields += `<p class="helper" id="ordering-note">${state.ordering === 'forgotten'
      ? '优先遇见本工具里还没访问过的文献，都读过时抽取最早访问的一组。'
      : '在候选集中等概率抽取，每篇文献机会相同。'}</p>`;
  }

  if (entrance === 'idea') {
    fields += materialField('材料范围（可选）');
    fields += `<div class="field"><span class="field-label">你的想法</span>
      <input id="draw-idea" type="text" value="${esc(state.ideaText || '')}"
        placeholder="写下一个念头、问题或主题，比如：读者如何判断一段文字是谁写的"></div>`;
    fields += `<details class="word-drawer"${state.wordDrawerOpen ? ' open' : ''}>
      <summary>从词云选词来代替这句话</summary>
      <div id="word-cloud-host"><p class="helper">展开后读取这组材料里的词。</p></div>
      <div id="word-picked" class="word-picked"></div>
    </details>`;
    fields += `<div class="fields-row">
      <label class="field small">探索方向<select id="draw-idea-direction">
        <option value="similar"${state.ideaDirection === 'similar' ? ' selected' : ''}>找相近的</option>
        <option value="dissimilar"${state.ideaDirection === 'dissimilar' ? ' selected' : ''}>找遥远的</option>
        <option value="range"${state.ideaDirection === 'range' ? ' selected' : ''}>自定义距离区间</option>
      </select></label>
      <label class="field small">随机窗口<input id="draw-tail" type="number" value="${state.tail}" min="1" max="100"></label>
    </div>`;
    fields += `<div class="fields-row${state.ideaDirection === 'range' ? '' : ' is-hidden'}" id="idea-range-fields">
      <label class="field small">最小余弦距离<input id="distance-min" type="number" value="${state.distanceMin}" min="0" max="2" step=".05"></label>
      <label class="field small">最大余弦距离<input id="distance-max" type="number" value="${state.distanceMax}" min="0" max="2" step=".05"></label>
    </div>`;
    fields += `<p class="helper">从最近或最远的一小段里随机取一篇，而不是每次都取那唯一最近的一篇。距离是向量空间里的几何事实；数值不是跨学科程度的保证。</p>`;
  }

  if (entrance === 'paper') {
    fields += `<label class="field">种子文献<div id="draw-seed-picker" class="picker-host"></div></label>`;
    fields += materialField('材料范围（可选）');
    fields += `<div class="fields-row">
      <label class="field small">探索方向<select id="draw-paper-direction">
        <option value="near"${state.paperDirection === 'near' ? ' selected' : ''}>找相似的</option>
        <option value="far"${state.paperDirection === 'far' ? ' selected' : ''}>找更远的</option>
        <option value="range"${state.paperDirection === 'range' ? ' selected' : ''}>自定义距离区间</option>
      </select></label>
      <label class="field small">随机窗口<input id="draw-tail" type="number" value="${state.tail}" min="1" max="100"></label>
    </div>`;
    fields += `<div class="fields-row${state.paperDirection === 'range' ? '' : ' is-hidden'}" id="paper-range-fields">
      <label class="field small">最小余弦距离<input id="distance-min" type="number" value="${state.distanceMin}" min="0" max="2" step=".05"></label>
      <label class="field small">最大余弦距离<input id="distance-max" type="number" value="${state.distanceMax}" min="0" max="2" step=".05"></label>
    </div>`;
    fields += `<p class="helper">种子附近随机，而不是取那唯一最近的一篇。</p>`;
  }

  $('#mode-fields').innerHTML = fields;

  if (entrance === 'paper') {
    // The seed defaults to the paper the reader was just on, or the last
    // one they drew. The entrance says "I already have a paper", and the
    // paper they have is almost always that one — making them search for
    // it first is a step they did not ask for.
    if (!state.seedKey) {
      // The paper just opened, then the ones drawn in this session, then
      // the recorded history — which is the one that is always there.
      const lastDrawn = (state.drawHistory || []).filter(Boolean)[0]
        || (state.recentKeys || []).find(key => key);
      state.seedKey = state.current?.key || lastDrawn || '';
    }
    const host = $('#draw-seed-picker');
    if (host && !host.getValue) {
      paperPicker(host, paperOptions(state.papers, state.seedKey),
        {value: state.seedKey, placeholder: '输入标题、作者或年份来搜索…',
         onChange: key => { state.seedKey = key; rememberEntrance(); }});
    }
  }
  if (entrance === 'idea' && $('#draw-idea')) $('#draw-idea').focus();
  bindMaterialField();

  const ordering = $('#draw-ordering');
  if (ordering) ordering.onchange = () => {
    state.ordering = ordering.value;
    const note = $('#ordering-note');
    if (note) note.textContent = state.ordering === 'forgotten'
      ? '优先遇见本工具里还没访问过的文献，都读过时抽取最早访问的一组。'
      : '在候选集中等概率抽取，每篇文献机会相同。';
    // The line under the draw button is the one the reader reads before
    // clicking, so it has to follow the control. It used to be set only
    // when the whole panel was rendered, and the two then said different
    // things at the same time.
    updateDrawExplanation();
    rememberEntrance();
    // The panel is not rebuilt here: that would replace the select the
    // reader is using, and the focus would go with it.
  };
  const ideaDirection = $('#draw-idea-direction');
  if (ideaDirection) ideaDirection.onchange = () => {
    state.ideaDirection = ideaDirection.value;
    const range = $('#idea-range-fields');
    // `hidden` is only a hint: a rule with `display:flex` overrides it, so
    // the fields have to be hidden by a class the stylesheet knows.
    if (range) range.classList.toggle('is-hidden', state.ideaDirection !== 'range');
    updateDrawExplanation();
    rememberEntrance();
  };
  const paperDirection = $('#draw-paper-direction');
  if (paperDirection) paperDirection.onchange = () => {
    state.paperDirection = paperDirection.value;
    const range = $('#paper-range-fields');
    if (range) range.classList.toggle('is-hidden', state.paperDirection !== 'range');
    updateDrawExplanation();
    rememberEntrance();
  };
  const drawer = $('.word-drawer');
  if (drawer) drawer.ontoggle = () => {
    state.wordDrawerOpen = drawer.open;
    if (drawer.open) loadWordCloud();
  };
  if (drawer && drawer.open) loadWordCloud();

  updateDrawExplanation();
}

/* What the draw will do, in one place. The controls and this line are
   derived from the same state, so they cannot say different things. */
function updateDrawExplanation(){
  const box = $('#draw-explanation');
  if (!box) return;
  const entrance = state.entrance;
  box.textContent = {
    chance: state.ordering === 'forgotten'
      ? '优先遇见还没读过的文献，都读过时抽取最早访问的一组。'
      : '在完整候选集中等概率抽取，每篇文献机会相同。',
    idea: state.ideaDirection === 'range'
      ? '先按真实语义距离筛选，再在候选集中等概率抽取。'
      : (state.ideaDirection === 'dissimilar'
        ? '把想法与全库比较，从最远的一小段里随机取一篇。「远」指在这个向量空间里离得远，不等于「不相关」。'
        : '把想法与全库比较，从最近的一小段里随机取一篇。'),
    paper: state.paperDirection === 'range'
      ? '以这篇为种子，按距离区间筛选后随机抽取。'
      : (state.paperDirection === 'far'
        ? '以这篇为种子，从离它最远的一小段里随机取一篇——不是取最远的那一篇。'
        : '以这篇为种子，从离它最近的一小段里随机取一篇——不是取最近的那一篇。'),
  }[entrance] || '';
}

/* ------------------------------------------------- the exploration in the URL */

// ADR-013: an exploration should be reproducible from its link. The
// entrance and its inputs go in the hash, so a link reproduces the setup
// — the draw itself is random, and the point is that it stays random.
function rememberEntrance() {
  const params = new URLSearchParams();
  params.set('e', state.entrance);
  if (state.rangeCorpusId) params.set('corpus', state.rangeCorpusId);
  if (state.rangeLabel) params.set('material', state.rangeLabel);
  if (state.entrance === 'chance' && state.ordering !== 'random') params.set('order', state.ordering);
  if (state.entrance === 'idea') {
    if (state.ideaText) params.set('q', state.ideaText);
    if (state.ideaDirection !== 'similar') params.set('dir', state.ideaDirection);
    if ((state.pickedTerms || []).length) params.set('terms', state.pickedTerms.join('|'));
  }
  if (state.entrance === 'paper') {
    if (state.seedKey) params.set('seed', state.seedKey);
    if (state.paperDirection !== 'near') params.set('dir', state.paperDirection);
  }
  setHashQuery(params);
}

function restoreEntrance() {
  const params = hashQuery();
  const entrance = params.get('e');
  if (entrance && ENTRANCES[entrance]) state.entrance = entrance;
  const corpus = params.get('corpus');
  if (corpus) {
    state.rangeCorpusId = corpus;
    state.rangeSources = [{source_type: 'corpus', source_id: corpus, label: params.get('material') || '研究集合'}];
  }
  if (params.get('material')) state.rangeLabel = params.get('material');
  if (params.get('order') === 'forgotten') state.ordering = 'forgotten';
  if (params.get('q')) state.ideaText = params.get('q');
  if (params.get('dir')) {
    if (state.entrance === 'paper') state.paperDirection = params.get('dir');
    else state.ideaDirection = params.get('dir');
  }
  if (params.get('terms')) state.pickedTerms = params.get('terms').split('|').filter(Boolean);
  if (params.get('seed')) state.seedKey = params.get('seed');
}

async function drawPaper(){
  const button = $('#draw');
  button.disabled = true;
  button.innerHTML = '<span class="spinner"></span> 正在抽取';
  try {
    const entrance = state.entrance;
    const picked = (state.pickedTerms || []).filter(Boolean);
    const ideaText = ($('#draw-idea')?.value || state.ideaText || '').trim();
    const tail = Number($('#draw-tail')?.value || state.tail || 5);
    const minDistance = Number($('#distance-min')?.value ?? state.distanceMin);
    const maxDistance = Number($('#distance-max')?.value ?? state.distanceMax);
    if ($('#draw-idea')) state.ideaText = ideaText;
    if ($('#draw-seed-picker')?.getValue) state.seedKey = $('#draw-seed-picker').getValue();
    state.tail = tail;

    let mode = 'random';
    let query = '';
    let seed = '';
    let extreme = 'similar';
    let min = 0;
    let max = 2;
    let terms = [];

    if (entrance === 'chance') {
      mode = state.ordering === 'forgotten' ? 'forgotten' : 'random';
    } else if (entrance === 'idea') {
      const direction = $('#draw-idea-direction')?.value || state.ideaDirection;
      state.ideaDirection = direction;
      if (picked.length && !ideaText) {
        mode = 'words';
        terms = picked;
      } else if (direction === 'range') {
        mode = 'distant';
        query = ideaText;
        min = minDistance;
        max = maxDistance;
      } else {
        mode = 'extreme';
        query = ideaText;
        extreme = direction === 'dissimilar' ? 'dissimilar' : 'similar';
      }
    } else {
      const direction = $('#draw-paper-direction')?.value || state.paperDirection;
      state.paperDirection = direction;
      seed = state.seedKey || '';
      if (direction === 'range') {
        mode = 'distant';
        min = minDistance;
        max = maxDistance;
      } else {
        // Near and far are the two tails of the ordering around this
        // paper, drawn from at random. A fixed distance floor would be a
        // claim about the library's geometry, and this library's
        // distances all sit below 0.75 — so "farther than 1.0" could never
        // return anything.
        mode = 'extreme';
        extreme = direction === 'far' ? 'dissimilar' : 'similar';
      }
    }

    rememberEntrance();

    const body = {
      mode, collection: '',
      corpus_id: state.rangeCorpusId || '',
      extreme, tail, terms, query, seed_key: seed,
      min_distance: min, max_distance: max,
      item_types: $$('#type-picker-host input[type=checkbox]:checked').map(i => i.dataset.type),
      exclude: state.excluded,
      articles_only: $('#articles-only')?.checked || false,
    };
    const result = await api('/draw', body);
    state.current = result.paper;
    state.excluded = [...new Set([...state.excluded, result.paper.key])];
    state.drawHistory = [result.paper.key, ...(state.drawHistory || [])].slice(0, 20);
    // The distance is on the paper the draw returned. It was checked in the
    // wrong place once, so the note never appeared and the reader had no
    // way to see how far the paper was from the one they started from.
    const paperDistance = result.paper && result.paper.distance;
    const distanceNote = typeof paperDistance === 'number' && Number.isFinite(paperDistance)
      ? `<span class="distance-note">与参照的余弦距离 ${paperDistance.toFixed(3)}</span>` : '';
    $('#draw-result').innerHTML = `<div class="box result-box"><div class="result-head"><span class="section-kicker">DRAWN</span><h2>这一次，遇见它</h2></div><span class="helper">从 ${result.candidates} 篇候选中随机抽取</span>${distanceNote}</div><div class="result-highlight">${card(result.paper)}</div><div class="actions"><button id="skip-paper" class="secondary">跳过，再抽一篇</button><button id="reset-round" class="link-button">清空本轮排除记录</button></div>`;
    bindCards($('#draw-result'));
    $('#skip-paper').onclick = action(async () => { await api('/papers/' + state.current.key + '/skip', {}); await drawPaper(); });
    $('#reset-round').onclick = () => { state.excluded = []; notice('本轮排除记录已清空。'); };
    if (result.semantic?.warnings?.length) notice(result.semantic.warnings.join('\n'));
  } finally {
    button.disabled = false;
    button.innerHTML = '✳ 抽一篇论文 <span>↗</span>';
  }
}

async function openPaper(key){const data=await api('/papers/'+key);state.current=data.paper;state.feedback=data.feedback;if(location.hash!=='#explorer')location.hash='explorer';else await renderExplorer();}
function cloudConsent(){return `<label class="check"><input id="cloud-consent" type="checkbox">将选中的文本发送给 ${esc(state.ai.provider||'当前 AI 服务')} / ${esc(state.ai.model||'模型')}，可能产生费用</label>`}
async function consumeHandoff(){try{const key=localStorage.getItem('paper-roulette.selected-key');if(key&&/^[A-Z0-9]{8}$/.test(key)){localStorage.removeItem('paper-roulette.selected-key');return key}}catch(e){}return ''}
async function renderExplorer(){const handoff=await consumeHandoff();if(handoff&&state.current?.key!==handoff){try{state.current=(await api('/papers/'+handoff)).paper;state.feedback=(await api('/papers/'+handoff)).feedback}catch(e){notice('无法打开指定的论文：'+e.message,true)}}if(!state.current){$('#content').innerHTML=intro('PAPER EXPLORER','从一篇论文开始','抽取一篇论文，或从文献库中选择。')+`<div class="box"><label class="field">搜索文献<input id="explorer-search" type="search" placeholder="标题、作者或标签"></label><div id="explorer-results" class="paper-grid"></div></div>`;const search=()=>{const q=$('#explorer-search').value.toLowerCase();const items=state.papers.filter(p=>(p.title+' '+p.authors.join(' ')).toLowerCase().includes(q)).slice(0,12);$('#explorer-results').innerHTML=items.map(card).join('')||empty('没有找到匹配文献。');bindCards($('#explorer-results'))};$('#explorer-search').oninput=search;search();return}const p=state.current,f=state.feedback;$('#content').innerHTML=intro('PAPER EXPLORER','沿着一篇论文，往深处走','从问题和方法出发，把每一个判断带回证据。')+`<div class="detail-layout"><div><section class="box"><div class="paper-meta">${esc(p.year||'年份未提供')} · ${esc(p.journal||p.item_type||'Zotero 文献')}</div><h2 class="paper-title">${esc(p.title)}</h2><p class="paper-meta">${esc((p.authors||[]).join(' / '))}</p><div>${(p.tags||[]).slice(0,12).map(t=>`<span class="badge">${esc(t)}</span>`).join('')}</div><div class="actions"><a class="secondary" href="${esc(p.zotero_uri||'zotero://select/library/items/'+p.key)}">在 Zotero 中打开 ↗</a><button id="favorite" class="secondary">${f.favorite?'★ 已收藏':'☆ 收藏论文'}</button><button id="read" class="secondary">${f.read?'✓ 已读':'标记已读'}</button><button id="add-current" class="secondary">+ 加入速刷</button></div><h3>摘要</h3><p class="abstract-full">${esc(p.abstract||'Zotero 中没有摘要。AI 将检查全文是否可用，并说明材料范围。')}</p><p class="helper">Zotero key: ${esc(p.key)}${p.doi?' · DOI: '+esc(p.doi):''}</p></section><section class="box"><span class="section-kicker">PAPER EXPLORER</span><h2>AI 深度挖掘</h2><p class="muted">问题、理论、方法与操作化、隐含假设、局限、迁移可能、库内联系。</p><label class="field">想特别追问什么？<textarea id="paper-question" placeholder="选填，例如：这个研究如何把理论概念转成可观察的变量？"></textarea></label>${cloudConsent()}<div class="actions"><button id="analyze-paper" class="primary">开始深度挖掘 ↗</button><button id="related" class="secondary">查找语义关联</button></div><p class="helper">引文会逐字核对；页码标为 PDF 物理页。长文分段处理，材料缺失时会明确标注。</p><div id="paper-job"></div></section><section id="paper-report"></section><section id="related-results" class="paper-grid"></section></div><aside><section class="box"><span class="section-kicker">A THOUGHT TO KEEP</span><h2>给未来的自己</h2><label class="field">阅读笔记与灵感<textarea id="paper-note" rows="9" placeholder="一个问题，一点异议，或者一个意外的联系。">${esc(f.note||'')}</textarea></label><div class="actions"><button id="save-note" class="primary">保存笔记</button><button id="export-note" class="secondary">导出笔记 Markdown</button><a class="secondary" id="export-note-html" href="/api/notes/${esc(p.key)}/export?format=html" target="_blank" rel="noopener">复制到 OneNote</a></div><p class="helper">保存在本工具的探索记录中。</p></section><section class="box"><h3>不急着读完</h3><p class="muted">一次偶遇也可以只留下一个问题。收藏、跳过、回来再看，都算探索的一部分。</p><a class="link-button" href="#discoveries">回到我的发现 →</a></section></aside></div>`;$('#favorite').onclick=action(async()=>{state.feedback=await api('/papers/'+p.key+'/feedback',{favorite:!state.feedback.favorite});$('#favorite').textContent=state.feedback.favorite?'★ 已收藏':'☆ 收藏论文'});$('#read').onclick=action(async()=>{state.feedback=await api('/papers/'+p.key+'/feedback',{read:!state.feedback.read});$('#read').textContent=state.feedback.read?'✓ 已读':'标记已读'});$('#save-note').onclick=action(async()=>{state.feedback=await api('/papers/'+p.key+'/feedback',{note:$('#paper-note').value});notice('笔记已保存。')});$('#add-current').onclick=()=>addBasket(p);$('#export-note').onclick=action(async()=>{const text=$('#paper-note').value.trim();if(!text)throw Error('笔记是空的，没有可导出的内容。');const meta=[p.title,(p.authors||[]).join(' / '),p.year?String(p.year):'',p.journal||'',p.doi?'DOI: '+p.doi:''].filter(Boolean);const markdown=['---','title: "'+p.title.replace(/"/g,"'")+'"','paper_key: '+p.key,'---','','# '+p.title,'','> '+meta.join(' · '),'','## 我的笔记','',text,''].join('\n');try{await navigator.clipboard.writeText(markdown);notice('笔记已复制为 Markdown（含题录信息）。')}catch{const blob=new Blob([markdown],{type:'text/markdown'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=p.key+'-note.md';a.click();URL.revokeObjectURL(url);notice('笔记已导出为 Markdown 文件。')}});$('#analyze-paper').onclick=action(()=>startAnalysis({keys:[p.key],question:$('#paper-question').value},'#paper-job','#paper-report',{scope:'paper',key:p.key}));$('#related').onclick=action(async()=>{$('#related-results').innerHTML='<p class="loading"><span class="spinner"></span>查询现有语义索引…</p>';const result=await api('/semantic?seed_key='+p.key+'&limit=8');$('#related-results').innerHTML=result.papers.filter(x=>x.key!==p.key).map(card).join('')||empty('该论文暂无可用的索引邻居。');bindCards($('#related-results'));if(result.warnings?.length)notice(result.warnings.join('\n'))});}
function coverageName(v){return ({fulltext:'全文',partial:'部分全文',abstract:'仅摘要',metadata:'仅元数据'})[v]||String(v||'见材料说明')}
async function copyReport(reportId){const response=await fetch('/api/reports/'+reportId+'/markdown');const text=await response.text();try{await navigator.clipboard.writeText(text);notice('报告已复制到剪贴板。')}catch{notice('复制失败，请改用「下载 Markdown」。')}}
// The field and axis vocabularies come from the server (see /api/bootstrap),
// because with ninety-odd field labels a second copy here drifts and the
// reader ends up seeing an English field name inside a Chinese report.
// These placeholders are replaced on boot; they exist so a render that races
// the bootstrap shows nothing rather than a crash.
let LEDGER_LABELS={};
let LEDGER_LEGACY_LABELS={research_question:'研究问题',theoretical_framework:'理论框架',core_constructs:'核心构念',argument_structure:'论证结构',assumptions:'隐含假设',limitations:'作者自陈局限',findings:'主要发现',unit_of_analysis:'分析单位',context:'研究情境',data:'数据',method:'方法',operationalization:'操作化',scope_and_inclusion:'范围与纳入标准',gaps:'研究缺口'};
const LEDGER_KINDS={theoretical:'理论论文',empirical:'实证论文',method:'方法论文',review:'综述',unknown:'类型未判定'};
// Take the vocabularies the server owns. Called once, before the first render,
// so every view below reads a single source of truth for field and axis names.
function applyVocabulary(vocabulary){
  if(!vocabulary)return;
  if(vocabulary.fields)LEDGER_LABELS=vocabulary.fields;
  if(vocabulary.axes)LEDGER_AXES=vocabulary.axes;
  if(vocabulary.axis_labels)LEDGER_AXIS_LABELS=vocabulary.axis_labels;
  if(vocabulary.profiles)LEDGER_PROFILES=vocabulary.profiles;
  if(vocabulary.modules)LEDGER_MODULES=vocabulary.modules;
  if(vocabulary.statuses)LEDGER_STATUS_LABELS=vocabulary.statuses;
}
function fieldLabel(name){return LEDGER_LABELS[name]||LEDGER_LEGACY_LABELS[name]||name}
// Why a field is empty, per status. These are different sentences because they
// are different findings: 「作者未报告」 is a claim about the paper, the others
// are claims about what was read. Saying 「无可用证据」 for all of them was the
// conflation the six-value vocabulary exists to remove.
const LEDGER_EMPTY={present:'',not_applicable:'这一项对该研究类型不适用，不算缺陷',not_reported:'已读全文，作者未报告这一项',not_found:'已读材料中没有找到这一项',source_incomplete:'材料不足以判断，不代表作者没有报告',uncertain:'存在歧义或资料不足'};
// Old records used one word, no_evidence, for every case. Those are shown as
// unresolved rather than given a sentence the record does not support.
const LEDGER_LEGACY_EMPTY='旧记录未区分「作者未报告」与「未找到」，需人工确认';
// The three axes and the profiles, in the same names the server module uses.
// These fallbacks are replaced on boot by whatever /api/bootstrap serves, so
// the Python modules stay the single source of truth; they are here only so a
// render that somehow precedes the bootstrap still shows Chinese rather than
// raw keys.
let LEDGER_AXES={
  document_genres:{research_article:'研究论文',review_article:'综述论文',essay:'论说文',book_chapter:'书籍章节',conference_paper:'会议论文',dissertation:'学位论文',research_report:'研究报告',method_resource_paper:'方法或资源论文'},
  knowledge_operations:{empirical_testing:'实证检验',interpretation:'阐释',theory_construction:'理论建构',theory_synthesis:'理论综合',conceptual_analysis:'概念分析',normative_argument:'规范性论证',historical_explanation:'历史解释',method_development:'方法开发',evidence_synthesis:'证据综合',formal_derivation:'形式推导',speculative_reasoning:'思辨推理'},
  evidence_regimes:{empirical:'经验材料',experimental:'实验',statistical:'统计',interview_observational:'访谈或观察',textual:'文本',archival:'档案',historical:'史料',conceptual:'概念',formal_mathematical:'形式或数学',computational:'计算',mixed:'混合'},
};
let LEDGER_PROFILES={empirical:'实证研究',qualitative_mixed:'定性与混合方法',theoretical_conceptual:'理论与概念研究',philosophical_normative:'哲学与规范研究',interpretive_humanities:'阐释与人文研究',historical_archival:'历史与档案研究',literature_review_synthesis:'综述与知识综合',methods_models_resources:'方法、模型与资源'};
let LEDGER_MODULES={formal:'形式研究',speculative:'思辨与未来研究'};
let LEDGER_AXIS_LABELS={document_genres:'文本类型',knowledge_operations:'知识活动',evidence_regimes:'证据制度'};
let LEDGER_STATUS_LABELS={};
function emptyReason(field){
  const status=field&&field.status;
  if(status==='no_evidence')return LEDGER_LEGACY_EMPTY;
  return LEDGER_EMPTY[status]||LEDGER_EMPTY.uncertain;
}
function ledgerView(ledger){
  if(!ledger||!ledger.fields||!Object.keys(ledger.fields).length)return '';
  const rows=Object.entries(ledger.fields).map(([name,field])=>{
    const label=fieldLabel(name);
    if(!field.value||field.status==='no_evidence'||field.status==='not_reported'||field.status==='not_found'||field.status==='source_incomplete'||field.status==='not_applicable'){
      const review=field.status==='no_evidence'||field.needs_review;
      return `<div class="ledger-row empty"><span class="ledger-name">${esc(label)}</span><span class="ledger-empty${review?' review':''}">${esc(emptyReason(field))}</span></div>`;
    }
    const ev=(field.evidence||[])[0]||{};
    const trace=ev.quote?`<blockquote class="evidence">${esc(ev.quote)}${ev.page?`<small>PDF 物理页 ${esc(ev.page)}</small>`:`<small>摘要</small>`}</blockquote>`:'';
    return `<div class="ledger-row"><span class="ledger-name">${esc(label)}</span><span class="ledger-value">${esc(field.value)}</span>${trace}</div>`;
  }).join('');
  const ratio=Number.isFinite(ledger.coverage_ratio)?Math.round(ledger.coverage_ratio*100):0;
  const profile=profileLine(ledger.document_profile);
  return `<details class="ledger"><summary>研究画像 · ${esc(LEDGER_KINDS[ledger.kind]||ledger.kind||'类型未判定')} · ${ledger.filled||0}/${ledger.total||0} 个字段有证据（${ratio}%）</summary>`+
    `${profile}`+
    `<p class="coverage">每个字段都附上它所在的原文与 PDF 物理页；没有证据的字段不猜，并说明是「作者未报告」还是「我们没读到」——两者不是一回事。</p>${rows}`+
    `${(ledger.warnings||[]).map(w=>`<p class="report-warning">${esc(w)}</p>`).join('')}</details>`;
}
// The three axes, when the record carries them. A migrated record has none and
// says so: an empty axis there means "not judged", not "none of these".
function profileLine(profile){
  if(!profile)return '';
  const parts=[];
  // The axis order and names come from the server vocabulary; the fallback
  // order is the same one document_profile.AXES declares.
  const axes=Object.keys(LEDGER_AXIS_LABELS).length?Object.keys(LEDGER_AXIS_LABELS):['document_genres','knowledge_operations','evidence_regimes'];
  for(const axis of axes){
    const label=LEDGER_AXIS_LABELS[axis]||axis;
    const names=(profile[axis]||[]).map(item=>LEDGER_AXES[axis]?.[item.label]||item.label);
    const review=(profile[axis]||[]).some(item=>item.needs_review);
    parts.push(`${label}：${names.length?names.map(esc).join(' / '):'未判定'}${review?'（需确认）':''}`);
  }
  const profiles=(profile.research_profiles||[]).map(item=>{
    const name=LEDGER_PROFILES[item.profile]||item.profile;
    const modules=(item.modules||[]).map(m=>LEDGER_MODULES[m]||m);
    const status=item.status==='provisional'?'（仅题录/摘要，初步）':(item.status==='needs_review'?'（需确认）':'');
    return `${name}${modules.length?'＋'+modules.join('＋'):''}${status}`;
  });
  if(profiles.length)parts.push(`研究画像：${esc(profiles.join(' / '))}`);
  const note=profile.migrated?'（三轴为迁移所得，未做判断，需人工确认）':'';
  return `<p class="coverage">${parts.join(' · ')}${note}</p>`;
}
async function attachReport(reportId){
  const plan=await api('/reports/'+reportId+'/attach');
  if(!plan.steps.length)throw Error('这份报告没有可以挂载的内容。');
  const kindName={standalone:'独立笔记',child:'子笔记',pointer:'指针笔记'};
  const lines=plan.steps.map(s=>`· ${kindName[s.kind]||s.kind}：${s.title||s.item_key}（${s.action==='update'?'更新已有':'新建'}，${(s.bytes/1024).toFixed(1)} KB）`);
  let text=`将写入你的 Zotero：\n\n${lines.join('\n')}\n\n共 ${(plan.total_bytes/1024).toFixed(1)} KB。\n${plan.note}`;
  if(plan.missing&&plan.missing.length)text+=`\n\n注意：有 ${plan.missing.length} 篇文献已不在库里，会被跳过。`;
  if(plan.steps.some(s=>s.action==='update'))text+='\n\n已有的笔记会就地更新，不会多出一份。';
  if(!confirm(text))return;
  const result=await api('/reports/'+reportId+'/attach',{pointers:true});
  const failed=(result.failures||[]).length;
  notice(`已写入 Zotero，共 ${result.steps.length} 条笔记。${failed?`其中 ${failed} 条失败，其余成功。`:'在库中按标签「Paper Roulette」可以找到它们。'}`);
}

// The profile's own evaluation: one verdict per dimension, with the reason.
// There is no total score, on purpose — the dimensions answer different
// questions and a sum would look comparable while meaning nothing.
const EVAL_VERDICTS={adequate:'站得住',partial:'部分成立',weak:'偏弱',not_assessable:'材料不足以判断',not_applicable:'对该研究类型不适用'};
function evaluationView(evaluation){
  if(!evaluation)return '';
  const rows=(evaluation.dimensions||[]).map(entry=>{
    const verdict=EVAL_VERDICTS[entry.verdict]||entry.verdict||'未判定';
    const reason=entry.reason?`<div class="eval-reason">${esc(entry.reason)}</div>`:'';
    return `<div class="eval-row ${esc(entry.verdict||'')}"><span class="eval-name">${esc(entry.name||entry.key)}</span><span class="eval-verdict">${esc(verdict)}</span>${reason}</div>`;
  }).join('');
  const skipped=evaluation.skipped?`<p class="report-warning">未评价：${esc(evaluation.skipped)}</p>`:'';
  if(!rows&&!skipped)return '';
  return `<details class="ledger eval"><summary>按研究类型评价${evaluation.profile?'（'+esc(LEDGER_PROFILES[evaluation.profile]||evaluation.profile)+'）':''}</summary>`+
    `<p class="coverage">逐维度判断，不给总分：这些维度回答不同的问题，加总没有意义。`+
    `「材料不足以判断」不等于「做得差」。</p>${skipped}${rows}</details>`;
}
// Which claims bear on which. Shown as a list rather than a picture: an edge
// is a judgement with a reason, and the reason is the useful part.
const RELATION_NAMES={supports:'支持',challenges:'挑战',rebuts:'反驳',qualifies:'限定',defines:'定义',interprets:'阐释',derives_from:'推导自',instantiates:'具体体现',responds_to:'回应',extends:'扩展',refines:'修正',reinterprets:'重新阐释',reframes:'重新界定',synthesizes:'综合',complements:'互补',analogizes:'类比迁移'};
function graphView(graph){
  if(!graph)return '';
  const nodes=graph.nodes||[], edges=graph.edges||[];
  if(!nodes.length)return '';
  const byId={}; nodes.forEach(n=>{byId[n.id]=n});
  const claims=nodes.filter(n=>n.kind==='source').length;
  const rows=edges.map(edge=>{
    const from=byId[edge.from]||{}, to=byId[edge.to]||{};
    return `<div class="edge-row"><span class="edge-rel">${esc(RELATION_NAMES[edge.relation]||edge.relation)}</span>`+
      `<span class="edge-ends">${esc((from.text||'').slice(0,60))} → ${esc((to.text||'').slice(0,60))}</span>`+
      `${edge.why?`<div class="eval-reason">${esc(edge.why)}</div>`:''}</div>`;
  }).join('');
  const note=edges.length?'':'<p class="coverage">本次没有抽取出论证关系：材料里这些论断之间没有可报告的关系，或没有找到。</p>';
  return `<details class="ledger graph"><summary>论证图谱 · ${nodes.length} 个节点（其中 ${claims} 条有原文依据）· ${edges.length} 条关系</summary>`+
    `<p class="coverage">节点取自已逐字核验的论断；归属为「本工具的综合」的节点是工具的判断，不是作者的原话。</p>${rows}${note}</details>`;
}
// What a batch comparison may and may not put together.
function comparabilityView(comparability){
  if(!comparability)return '';
  const pairs=comparability.not_comparable||[];
  if(!comparability.judged&&!pairs.length)return `<p class="report-warning">可比性：${esc(comparability.note||'未做判断。')}</p>`;
  const parts=[];
  if(comparability.basis)parts.push(`共同基础：${esc(comparability.basis)}`);
  if(comparability.note)parts.push(esc(comparability.note));
  const rows=pairs.map(row=>`<div class="edge-row"><span class="edge-ends">${esc(row.a)} ✕ ${esc(row.b)}</span><div class="eval-reason">${esc(row.why)}</div></div>`).join('');
  return `<details class="ledger graph"><summary>可比性${comparability.judged?'':'（未做判断）'}${pairs.length?` · ${pairs.length} 对不可比`:''}</summary>`+
    `${parts.length?`<p class="coverage">${parts.join(' · ')}</p>`:''}${rows}</details>`;
}
function claimBlock(claim){return `<div class="claim"><span class="claim-kind ${esc(claim.kind)}">${esc(({source:'原文陈述',inference:'AI 推断',uncertain:'待核'})[claim.kind]||'待核')}</span>${esc(claim.text)}${(claim.evidence||[]).map(ev=>`<blockquote class="evidence">${esc(ev.quote)}${/^[A-Z0-9]{8}$/.test(ev.key||'')?`<a href="zotero://select/library/items/${esc(ev.key)}">${esc(ev.key)} · ${ev.page?'PDF 物理页 '+esc(ev.page):'摘要'} ↗</a>`:`<small>${esc(ev.key)} · ${ev.page?'PDF 物理页 '+esc(ev.page):'摘要'}</small>`}</blockquote>`).join('')}</div>`}

/* A section reads as prose when it has paragraphs, and as claims when it does
   not. Both forms show the same evidence: the paragraphs are the readable form
   of the claims, not a separate account of them.

   The claims stay collapsed underneath rather than hidden. Hiding them would
   mean the reader gets fluent text with no way to check it, which is the
   failure this layer exists to avoid, not to reintroduce. */
function sectionView(section,index){
  const paragraphs=section.paragraphs||[];
  const claims=section.claims||[];
  const heading=`<h3>${esc(section.heading)}</h3>`;
  if(!paragraphs.length){
    return `<section class="report-section">${heading}${claims.map(claimBlock).join('')}</section>`;
  }
  // Which claims a paragraph rests on. A claim carries its own id when the
  // paragraph was written against a plan (cross-paper reports namespace it by
  // paper, `KEY:s1.c1`), and positional ids are the fallback for a report whose
  // claims predate that. Matching only positionally meant every cross-paper
  // paragraph expanded to nothing, because `s1.c1` never equals `KEY:s1.c1`.
  const byId=new Map(claims.filter(c=>c&&c.id).map(c=>[String(c.id),c]));
  const positional=(refs,ci)=>{
    for(const ref of refs){
      const m=/^s(\d+)\.c(\d+)$/.exec(String(ref));
      if(m&&Number(m[1])===index+1&&Number(m[2])===ci+1)return true;
    }
    return false;
  };
  const prose=paragraphs.map(p=>{
    const refs=(p.claim_refs||[]);
    const related=claims.filter((c,ci)=>byId.size
      ? refs.some(ref=>byId.get(String(ref))===c)
      : positional(refs,ci));
    const body=esc(p.text);
    if(!related.length)return `<p class="para">${body}</p>`;
    return `<details class="para-block"><summary><span class="para">${body}</span>`
      +`<span class="para-refs">依据 ${related.length} 条论断 · 展开核查</span></summary>`
      +`<div class="para-claims">${related.map(claimBlock).join('')}</div></details>`;
  }).join('');
  const all=claims.length?`<details class="section-claims"><summary>本节全部论断（${claims.length} 条）</summary>`
    +claims.map(claimBlock).join('')+`</details>`:'';
  return `<section class="report-section">${heading}${prose}${all}</section>`;
}

function reportView(value,reportId='',nested=false){const exportLink=reportId?`<a class="secondary" href="/api/reports/${esc(reportId)}/markdown" download>下载 Markdown</a>`:'';const htmlLink=reportId?`<a class="secondary" href="/api/reports/${esc(reportId)}/html" target="_blank" rel="noopener">复制到 OneNote</a>`:'';const copyBtn=reportId?`<button class="link-button" data-copy-report="${esc(reportId)}">复制到剪贴板</button>`:'';const attachBtn=reportId?`<button class="secondary" data-attach-report="${esc(reportId)}">保存到 Zotero</button>`:'';const sections=(value.sections||[]).map((section,i)=>sectionView(section,i)).join('');return `<div class="report-view ${nested?'':'box'}"><div class="report-heading"><h2>${esc(value.title||'探索报告')}</h2><span class="heading-actions">${exportLink}${htmlLink}${attachBtn}${copyBtn}</span></div><p class="coverage">材料范围：${esc(coverageName(value.coverage))} · ${esc(value.model||state.ai.model||'')}</p>${(value.warnings||[]).map(w=>`<p class="report-warning">${esc(w)}</p>`).join('')}${sections}${evaluationView(value.evaluation)}${graphView(value.argument_graph)}${comparabilityView(value.comparability)}${ledgerView(value.ledger)}${(value.dimensions||[]).length?`<p class="coverage">本次比较维度（由模型就这批文献提出，非固定模板）：${value.dimensions.map(d=>`<span class="badge">${esc(d)}</span>`).join('')}</p>`:''}${(value.cards||[]).map(c=>`<details><summary>逐篇速览 · ${esc(c.title||c.source_keys?.[0]||'论文')}</summary>${reportView(c,'',true)}</details>`).join('')}${(value.failures||[]).map(f=>`<p class="report-warning">${esc(f.key)}：${esc(f.error)}</p>`).join('')}${matrixView(value)}</div>`}
function matrixView(value){const m=value.matrix;if(!m||!m.dimensions||!m.cells||!m.cells.length)return '';const dims=m.dimensions.map(d=>d.name);const keys=[...new Set(m.cells.map(c=>c.key))];const head=`<tr><th>文献</th>${dims.map(d=>`<th>${esc(d)}</th>`).join('')}</tr>`;const rows=keys.map(k=>`<tr><th>${esc(k)}</th>${dims.map(d=>{const cell=m.cells.find(c=>c.key===k&&c.dimension===d);if(!cell)return '<td class="na">—</td>';if(!cell.value||cell.status==='no_evidence'||cell.status==='not_reported'||cell.status==='not_found'||cell.status==='source_incomplete'||cell.status==='not_applicable')return '<td class="na">该维无证据</td>';return `<td>${esc(cell.value||'')}</td>`}).join('')}</tr>`).join('');const defs=m.dimensions.map(d=>`<li><b>${esc(d.name)}</b>：${esc(d.definition||'')}${d.output_format?`（写法：${esc(d.output_format)}）`:''}</li>`).join('');return `<details class="matrix"><summary>比较矩阵（行=文献，列=维度；空格表示该篇在这一维上没有可用证据）</summary><p class="helper">读列不读行：同一列里才能看出差异。</p><table class="matrix-table">${head}${rows}</table><ul class="dim-defs">${defs}</ul></details>`}
async function startAnalysis(body,jobTarget,reportTarget,owner){if(!$('#cloud-consent').checked)throw Error('请先确认将选中文本发送给当前 AI 服务。');const button=$('#analyze-paper')||$('#analyze-batch');if(button){if(button.disabled)throw Error('这个任务已经在进行中，请等待它完成。');button.disabled=true}try{const result=await api('/analyze',{...body,allow_cloud:true});const target=$(jobTarget);if(target)target.innerHTML=`<div class="job-bar"><span class="spinner"></span>任务已排队。报告与进度会自动保存。</div>`;notice('AI 任务已开始。你可以继续浏览，报告会保存在「我的发现」。');watchJob(result.job_id,jobTarget,reportTarget,owner);}finally{if(button)button.disabled=false}}
function watchJob(id,jobTarget,reportTarget,owner,onDone){
// `owner` decides whether the report belongs to the page the reader is
// on now. `onDone` is called when the job reaches a finished status — for
// the jobs whose work lands in the database rather than in a report, and
// where the page has to be redrawn to show it.
if(state.jobs.has(id))return;state.jobs.add(id);const poll=async()=>{try{const job=await api('/jobs/'+id);const el=$(jobTarget);if(el)el.innerHTML=`<div class="job-bar">${['queued','running'].includes(job.status)?'<span class="spinner"></span>':''}${esc(job.progress||job.status)}${job.error?'<p>'+esc(job.error)+'</p>':''}</div>`;if(['completed','partial','failed','interrupted'].includes(job.status)){state.jobs.delete(id);const here=jobOwnerMatches(owner);if(here){if(job.result?.report&&$(reportTarget))$(reportTarget).innerHTML=reportView(job.result.report,job.result.report_id);else if(job.result?.cards?.length&&$(reportTarget))$(reportTarget).innerHTML=job.result.cards.map(c=>reportView(c)).join('');}
if(typeof onDone==='function'){try{await onDone(job);}catch(error){notice(error.message,true);}return;}if(job.status==='completed')notice(here?'分析完成，报告已保存。':'分析完成，报告已保存到「我的发现」。');else notice((job.error||'部分论文未能完成，成功结果已保留。')+(here?'':' 报告可在「我的发现」中查看。'),job.status==='failed');return}setTimeout(poll,1800)}catch(error){state.jobs.delete(id);notice('任务状态查询失败：'+error.message+'。可在我的发现中查看已保存的报告。',true)}};poll();}
function jobOwnerMatches(owner){if(!owner)return true;if(owner.scope==='paper')return state.page==='explorer'&&state.current?.key===owner.key;if(owner.scope==='batch')return state.page==='batch';if(owner.scope==='journal')return state.page==='journals';return true}
async function renderBatch(){$('#content').innerHTML=intro('BATCH REVIEW','把论文放在一起，看看它们如何对话','订阅期刊的目录速刷、在库文献的期刊筛选、自己挑的组合——三种入口，同一套深度比较。')+`<div class="batch-tabs"><button data-batchmode="subscribed" class="active">订阅期刊速刷</button><button data-batchmode="library">在库文献速刷</button><button data-batchmode="custom">自定义速刷</button><button data-batchmode="corpus">用研究集合</button></div><div class="batch-columns"><section class="box" id="batch-source"></section><section><div class="box"><span class="section-kicker">YOUR READING SET</span><h2>这次一起读 <span id="set-count"></span></h2><div id="reading-set"></div><label class="field">阅读专题名称<input id="topic-name" type="text" placeholder="如：叙事沉浸与读者情绪"></label><div class="actions"><button id="save-topic" class="secondary">保存阅读专题</button></div><label class="field">整组追问（越具体，比较越有针对性）<textarea id="batch-question" placeholder="例如：这些研究对「读者参与」的操作化定义有哪些分歧？谁的证据更强？"></textarea></label>${cloudConsent()}<div class="actions"><button id="analyze-batch" class="primary">生成深度比较报告 ↗</button></div><p class="helper">每批最多 30 篇：先给每篇做证据提炼，再做跨文献比较；已验证的结果会缓存，缺少全文时单独标明。</p><div id="batch-job"></div></div></section></div><section id="batch-report"></section>`;
let batchmode='subscribed',lastPicks=[],selected=new Set();
const renderSet=()=>{const n=state.basket.size+state.external.length;$('#set-count').textContent='· '+n+' 篇';$('#reading-set').innerHTML=([...state.basket.values()].map(p=>`<div class="basket-row"><span class="title">${esc(p.title)}</span><button data-remove="${esc(p.key)}">移出</button></div>`).join('')+state.external.map((p,i)=>`<div class="basket-row"><span class="title">${esc(p.title)} <small>目录 / 摘要</small></span><button data-remove-external="${i}">移出</button></div>`).join(''))||empty('从左边加入文献，组成一个阅读集合。');$$('[data-remove]').forEach(b=>b.onclick=()=>{state.basket.delete(b.dataset.remove);$('#basket-count').textContent=state.basket.size;renderSet()});$$('[data-remove-external]').forEach(b=>b.onclick=()=>{state.external.splice(Number(b.dataset.removeExternal),1);renderSet()})};
const selBar=()=>selected.size?`<div class="selbar"><span>已选 <b>${selected.size}</b> 条</span><button class="secondary" data-sel="add">加入速刷</button><button class="secondary" data-sel="keep">存入 Zotero</button><button class="secondary" data-sel="translate">AI 翻译</button><button class="link-button" data-sel="all">全选</button><button class="link-button" data-sel="none">取消选择</button></div>`:'';
const refreshBar=()=>{const slot=$('#selbar-slot');if(slot)slot.innerHTML=selBar();$$('[data-sel]').forEach(x=>x.onclick=action(()=>selAction(x.dataset.sel)));$$('[data-pick]').forEach(box=>box.onchange=()=>{box.checked?selected.add(box.dataset.pick):selected.delete(box.dataset.pick);refreshBar()});$$('[data-open]').forEach(b=>b.onclick=action(()=>openPaper(b.dataset.open)))};
const selAction=async kind=>{if(kind==='none'){selected.clear();refreshBar();return}if(kind==='all'){lastPicks.forEach(p=>selected.add(p.external_id||p.key));refreshBar();return}const rows=lastPicks.filter(p=>selected.has(p.external_id||p.key));if(!rows.length)throw Error('请先勾选条目。');
if(kind==='add'){rows.forEach(p=>{if(p.key){const paper=state.papers.find(x=>x.key===p.key);if(paper)state.basket.set(p.key,paper)}else if(!state.external.some(i=>i.external_id===p.external_id))state.external.push(p)});$('#basket-count').textContent=state.basket.size;renderSet();notice(`已把 ${rows.length} 条加入速刷集合。`);return}
if(kind==='keep'){let ok=0;for(const p of rows){if(!p.doi){notice(`「${String(p.title).slice(0,30)}」没有 DOI，已跳过。`,true);continue}await api('/deposit',{external_id:p.external_id||p.key,title:p.title,journal:p.journal||'',doi:p.doi,date:p.date||'',url:p.url||'',abstract:p.abstract||'',source:p.source||'',collection:'',reason:'',translated_title:(p.zh&&p.zh.title)||''});ok++}notice(`已提交 ${ok} 条到 Zotero。`);return}
if(kind==='translate'){const r=await api('/translate',{items:rows.map(p=>({external_id:p.external_id||p.key,title:p.title,abstract:p.abstract||''})),allow_cloud:true});let done=0;r.items.forEach(row=>{const hit=lastPicks.find(p=>(p.external_id||p.key)===row.external_id);if(hit&&row.status==='translated'){hit.zh=row;done++}});renderList();notice(`已翻译 ${done} 条。${(r.warnings||[]).join(' ')}`)}};
const pickRow=p=>{const id=p.external_id||p.key;const tr=p.zh?`<div class="translation"><p class="translation-label">AI 翻译</p><p class="translated-title">${esc(p.zh.title||'')}</p>${p.zh.abstract?`<p class="translated-abstract">${esc(p.zh.abstract)}</p>`:''}</div>`:'';return `<div class="pick-row"><label class="pick-check"><input type="checkbox" data-pick="${esc(id)}" ${selected.has(id)?'checked':''}></label><div class="pick-body"><div class="meta">${esc(p.date||'')}${p.journal?' · '+esc(p.journal):''}${p.rank?' · 推荐序 '+esc(p.rank):''}${p.issue?' · 第 '+esc(p.issue)+' 期':''}${p.key?' · 已在库':''}</div><h3>${esc(p.title)}</h3>${tr}${p.fit?`<p class="pick-fit"><span class="claim-kind">为什么值得读</span>${esc(p.fit)}</p>`:''}${p.caution?`<p class="pick-caution"><span class="claim-kind">注意</span>${esc(p.caution)}</p>`:''}${p.abstract?`<p class="abstract-full">${esc(String(p.abstract).slice(0,600))}${String(p.abstract).length>600?'…':''}</p>`:''}<div class="journal-actions">${p.url?`<a class="link-button" href="${esc(p.url)}" target="_blank" rel="noopener">原文 ↗</a>`:''}${p.key?`<button class="link-button" data-open="${esc(p.key)}">探索这篇 →</button>`:''}${p.doi?`<a class="link-button" href="https://doi.org/${esc(p.doi)}" target="_blank" rel="noopener">DOI ↗</a>`:''}</div></div></div>`};
const renderList=()=>{const host=$('#list-host');if(!host)return;host.innerHTML=`<div class="pick-list">${lastPicks.map(pickRow).join('')||empty('没有条目。')}</div>`;refreshBar()};
const consented=()=>{const c=$('#cloud-consent');if(!c||!c.checked)throw Error('请先勾选下方的发送确认框。');return true};
const loadCorpusMode=async()=>{
  const host=$('#batch-source');
  selected.clear();
  const list=(await api('/corpora')).corpora||[];
  if(!list.length){
    host.innerHTML='<h2>用研究集合</h2><p class="helper">还没有研究集合。先到「研究集合」页建一个，或在发现页用「材料范围」选一组材料并保存。</p>';
    return;
  }
  host.innerHTML=`<h2>用研究集合</h2><p class="helper">选一个集合，它的成员会直接成为这次一起读的文献。集合里的筛选条件与来源都在报告的材料范围里记着。</p>
    <div class="fields-row"><label class="field">研究集合<select id="corpus-select">${list.map(row=>`<option value="${esc(row.corpus_id||row.id)}">${esc(row.name||'未命名')}（${row.member_count||0} 篇 · ${esc(row.membership_mode||'live')}）</option>`).join('')}</select></label></div>
    <p class="helper" id="corpus-note"></p>`;
  const select=host.querySelector('#corpus-select');
  const note=host.querySelector('#corpus-note');
  const loadCorpusIntoSet=async()=>{
    const id=select.value;
    if(!id)return;
    const detail=await api('/corpora/'+id+'/detail');
    const members=detail.member_count||0;
    note.textContent=`「${detail.name}」有 ${members} 篇（${detail.membership_mode==='live'?'动态集合，成员随来源变化':'快照，成员固定'}）。每次最多分析 30 篇。`;
    if(members>30){
      note.textContent+=` 超过 30 篇，需要先缩小范围。`;
      select.disabled=true;
    }else{
      select.disabled=false;
      state.batchCorpusId=id;
      state.batchCorpusName=detail.name;
      const keys=(detail.sources||[]).length?[]:[];
      state.batchCorpusKeys=[];
      // The papers themselves come from the corpus endpoint; the
      // selection is applied when the analysis starts.
      const preview=await api('/corpora/'+id);
      state.batchCorpusKeys=(preview.members||[]).map(m=>m.zotero_key).filter(Boolean);
      selected.clear();
      state.batchCorpusKeys.forEach(key=>selected.add(key));
      refreshBar();
    }
  };
  select.onchange=action(loadCorpusIntoSet);
  await loadCorpusIntoSet();
};
const loadMode=async()=>{const host=$('#batch-source');selected.clear();
if(batchmode==='subscribed'){const subs=(await api('/subscriptions')).subscriptions;host.innerHTML=`<h2>订阅期刊速刷</h2><p class="helper">选定期刊后，工具抓取它的<b>完整目录</b>（不是从你已有的库里筛），再由 AI 结合你的问题挑出必读的几篇。</p>${subs.length?`<div class="fields-row"><label class="field">期刊<select id="jr-sub">${subs.map(s=>`<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('')}</select></label><label class="field small">最多选<input id="jr-picks" type="number" value="8" min="1" max="30"></label></div><label class="field">你的问题（筛选依据）<textarea id="jr-question" rows="3" placeholder="例如：我在做 AI 生成文本的作者身份判断，这批目录里哪些和这个问题直接相关？"></textarea></label><div class="fields-row"><label class="field small">期号<input id="jr-issue" type="text" placeholder="选填"></label><label class="field small">起始日期<input id="jr-since" type="text" placeholder="2026-01-01"></label><label class="field small">结束日期<input id="jr-until" type="text" placeholder="2026-12-31"></label><label class="field small">只看最新<input id="jr-latest" type="number" placeholder="选填"></label></div>${cloudConsent()}<div class="actions"><button id="jr-run" class="primary">抓目录并让 AI 筛选 ↗</button></div>`:empty('还没有订阅期刊。先到「期刊动态」订阅一本，这里就能直接对它的最新目录做速刷。')}<div id="list-host"></div><div id="selbar-slot"></div>`;
  const run=$('#jr-run');if(run)run.onclick=action(async()=>{consented();$('#list-host').innerHTML='<p class="loading"><span class="spinner"></span>抓取目录并筛选…（目录较大时约 1 分钟）</p>';const r=await api('/journal-review',{subscription:$('#jr-sub').value,question:$('#jr-question').value.trim(),max_picks:Number($('#jr-picks').value)||8,issue:$('#jr-issue').value.trim(),since:$('#jr-since').value.trim(),until:$('#jr-until').value.trim(),latest:Number($('#jr-latest').value)||0,allow_cloud:true});lastPicks=r.picks;selected.clear();$('#list-host').innerHTML=`<div class="report-heading"><h2>${esc(r.journal)} · 建议必读 ${r.picks.length} 篇</h2></div><p class="helper">审读目录 ${r.catalog_total} 条，实际评估 ${r.reviewed} 条${r.cached_feed?'（目录来自缓存）':''}。判断维度由模型就这批目录给出，不是固定模板。</p>${r.dimensions.length?`<p class="helper">它用的判断维度：${r.dimensions.map(d=>`<span class="badge">${esc(d)}</span>`).join('')}</p>`:''}${(r.warnings||[]).map(w=>`<p class="report-warning">${esc(w)}</p>`).join('')}<div id="list-host-inner"></div>${r.rejected_note?`<p class="helper">未入选说明：${esc(r.rejected_note)}</p>`:''}`;lastPicks=r.picks;const inner=$('#list-host-inner');inner.innerHTML=`<div class="pick-list">${lastPicks.map(pickRow).join('')||empty('没有条目入选，可放宽范围或换个问法。')}</div>`;refreshBar();notice(`已筛选：${r.picks.length} 篇建议必读。勾选后可批量加入速刷或存入 Zotero。`)})}
if(batchmode==='library'){host.innerHTML=`<h2>在库文献速刷</h2><p class="helper">从已有文献库按期刊/会议筛选。名称可能有拼写变体，可先让 AI 归类，<b>再人工确认</b>。</p>${cloudConsent()}<div class="actions"><button id="lib-venues" class="secondary">载入期刊列表</button><button id="lib-group" class="secondary">AI 归类（需确认）</button></div><div id="lib-out"></div><div id="list-host"></div><div id="selbar-slot"></div>`;
  $('#lib-venues').onclick=action(async()=>{$('#lib-out').innerHTML='<p class="loading"><span class="spinner"></span>读取期刊列表…</p>';const r=await api('/venues');lastPicks=[];selected.clear();$('#lib-out').innerHTML=`<p class="helper">库里共 ${r.total} 个期刊/会议名称，覆盖 ${r.papers_with_venue} 篇（全库 ${r.library_total} 篇）。点名称即筛选该刊文献。</p><div class="venue-list">${r.venues.slice(0,80).map(v=>`<div class="venue-row"><button class="link-button" data-venue="${esc(v.name)}">${esc(v.name)}</button><small>${v.count} 篇${v.year_from?' · '+v.year_from+'–'+v.year_to:''}</small></div>`).join('')}</div>`;renderList();$$('[data-venue]').forEach(b=>b.onclick=action(async()=>{const rows=state.papers.filter(p=>p.journal===b.dataset.venue).sort((a,c)=>String(c.date||'').localeCompare(String(a.date||'')));lastPicks=rows.slice(0,60);selected.clear();$('#list-host').innerHTML=`<h3>${esc(b.dataset.venue)} · ${rows.length} 篇</h3>`;renderList();notice(`已载入 ${lastPicks.length} 篇。勾选后可批量操作。`)}))});
  $('#lib-group').onclick=action(async()=>{consented();$('#lib-out').innerHTML='<p class="loading"><span class="spinner"></span>AI 正在归类期刊名称…</p>';const r=await api('/venues/group',{allow_cloud:true});lastPicks=[];selected.clear();$('#lib-out').innerHTML=`<p class="helper">以下是模型提出的归类，<b>请人工确认</b>后再用——它可能把同名不同刊并到一起。</p>${(r.warnings||[]).map(w=>`<p class="report-warning">${esc(w)}</p>`).join('')}${r.groups.map((g,i)=>`<div class="venue-group"><label class="check"><input type="checkbox" data-grp="${i}"> ${esc(g.label)} <small>（${g.count} 篇 / ${g.members.length} 个名称）</small></label><p class="helper">${esc(g.rationale)}</p><div class="badge-row">${g.members.map(m=>`<span class="badge">${esc(m.name)} · ${m.count}</span>`).join('')}</div></div>`).join('')}<div class="actions"><button id="grp-use" class="primary">把勾选的组加入速刷集合</button></div>`;const groups=r.groups;$('#grp-use').onclick=action(()=>{const ids=$$('[data-grp]').filter(x=>x.checked).map(x=>Number(x.dataset.grp));if(!ids.length)throw Error('请先勾选至少一个组。');const keys=new Set();ids.forEach(i=>groups[i].keys.forEach(k=>keys.add(k)));let added=0;keys.forEach(k=>{const paper=state.papers.find(p=>p.key===k);if(paper&&!state.basket.has(k)){state.basket.set(k,paper);added++}});$('#basket-count').textContent=state.basket.size;renderSet();notice(`已加入 ${added} 篇。`)})})}
if(batchmode==='corpus'){return loadCorpusMode();}
if(batchmode==='custom'){host.innerHTML=`<h2>自定义速刷</h2><p class="helper">按标题、作者或标签搜索，或从整个合集导入，自由增删。</p><div class="fields-row"><label class="field">标题、作者或标签<input id="batch-search" type="search" placeholder="查找你想放在一起读的文献"></label><label class="field">Zotero 合集<select id="batch-collection">${collectionOptions()}</select></label></div><div class="actions"><button id="batch-find" class="primary">搜索文献</button><button id="batch-semantic" class="secondary">语义检索</button><button id="batch-add-results" class="secondary">全部加入速刷</button><button id="batch-favorites" class="link-button">导入收藏</button></div><p id="batch-search-note" class="helper">搜索结果按日期降序；每次最多展示 40 篇。</p><div id="list-host"></div><div id="selbar-slot"></div>`;
  const search=async semantic=>{$('#list-host').innerHTML='<p class="loading"><span class="spinner"></span>读取文献…</p>';if(semantic){const q=$('#batch-search').value;if(!q.trim())throw Error('请先填写要检索的主题。');const data=await api('/semantic?'+new URLSearchParams({q,collection:$('#batch-collection').value,limit:40}));lastPicks=data.papers;if(data.warnings?.length)notice(data.warnings.join('\n'))}else{const data=await api('/library?'+new URLSearchParams({q:$('#batch-search').value,collection:$('#batch-collection').value,limit:'40'}));lastPicks=data.items;$('#batch-search-note').textContent=`符合条件 ${data.count} 篇，展示 ${lastPicks.length} 篇。`}selected.clear();renderList()};
  $('#batch-find').onclick=action(()=>search(false));$('#batch-semantic').onclick=action(()=>search(true));$('#batch-add-results').onclick=()=>{lastPicks.forEach(p=>{const paper=state.papers.find(x=>x.key===p.key);if(paper)state.basket.set(p.key,paper)});$('#basket-count').textContent=state.basket.size;renderSet();notice(`已加入当前展示的 ${lastPicks.length} 篇。`)};$('#batch-favorites').onclick=action(async()=>{const d=await api('/discoveries');d.feedback.filter(f=>f.favorite).forEach(f=>{const p=state.papers.find(x=>x.key===f.paper_key);if(p)state.basket.set(p.key,p)});$('#basket-count').textContent=state.basket.size;renderSet()})}
refreshBar()};
$('#save-topic').onclick=action(async()=>{const name=$('#topic-name').value.trim();if(!name)throw Error('请给阅读专题起个名字。');if(!state.basket.size)throw Error('请先加入 Zotero 文献。外部目录文献可先导入 Zotero。');await api('/topics',{name,keys:[...state.basket.keys()]});notice('阅读专题已保存，可在我的发现中再次打开。')});
$('#analyze-batch').onclick=action(()=>startAnalysis({keys:[...state.basket.keys()],external:state.external,question:$('#batch-question').value,corpus_id:state.batchCorpusId||''},'#batch-job','#batch-report',{scope:'batch'}));
$$('[data-batchmode]').forEach(b=>b.onclick=()=>{batchmode=b.dataset.batchmode;$$('[data-batchmode]').forEach(x=>x.classList.toggle('active',b===x));loadMode()});
renderSet();await loadMode();}
async function renderDiscoveries(){$('#content').innerHTML=intro('MY DISCOVERIES','偶遇之后，留下什么','每一次抽取、一个问题、一组论文，都可以成为下一次探索的起点。')+'<div class="discovery-tabs"><button data-record="history" class="active">偶遇记录</button><button data-record="favorites">收藏与阅读</button><button data-record="topics">阅读专题</button><button data-record="reports">分析报告</button><button data-record="notes">笔记与灵感</button><button data-record="jobs">任务记录</button></div><section id="records" class="box"></section><section id="saved-report"></section>';
const lookup=new Map(state.papers.map(p=>[p.key,p]));let d=await api('/discoveries');let jobs=(await api('/jobs')).jobs;let current='history';
const title=k=>lookup.get(k)?.title||k+'（Zotero 中暂不可见）';
const remove=async(url,message)=>{if(!confirm(message))return false;await api(url,{},'DELETE');return true};
const bind=()=>{bindCards($('#records'));$$('[data-copy-report]').forEach(b=>b.onclick=action(()=>copyReport(b.dataset.copyReport)));
$$('[data-topic]').forEach(b=>b.onclick=()=>{const topic=d.topics.find(t=>t.id===b.dataset.topic);state.basket=new Map(topic.paper_keys.map(k=>[k,lookup.get(k)]).filter(x=>x[1]));state.external=[];$('#basket-count').textContent=state.basket.size;location.hash='batch'});
$$('[data-report]').forEach(b=>b.onclick=action(async()=>{const report=await api('/reports/'+b.dataset.report);$('#saved-report').innerHTML=reportView(report.result,report.id);bind();$('#saved-report').scrollIntoView({behavior:'smooth'})}));
$$('[data-job]').forEach(b=>b.onclick=action(async()=>{const job=await api('/jobs/'+b.dataset.job);if(job.result?.report)$('#saved-report').innerHTML=reportView(job.result.report,job.result.report_id);else if(job.result?.cards?.length)$('#saved-report').innerHTML=job.result.cards.map(c=>reportView(c)).join('');else $('#saved-report').innerHTML=empty('这个任务没有留下可显示的结果。'+(job.error?' '+esc(job.error):''));$('#saved-report').scrollIntoView({behavior:'smooth'})}));
$$('[data-del-event]').forEach(b=>b.onclick=action(async()=>{if(!await remove('/api/history/'+b.dataset.delEvent,'删除这条偶遇记录？'))return;d=await api('/discoveries');notice('已删除这条记录。');render(current)}));
$$('[data-del-feedback]').forEach(b=>b.onclick=action(async()=>{if(!await remove('/api/feedback/'+b.dataset.delFeedback,'删除这篇文献的收藏、已读标记与笔记？'))return;d=await api('/discoveries');notice('已删除该文献的记录。');render(current)}));
$$('[data-del-topic]').forEach(b=>b.onclick=action(async()=>{if(!await remove('/api/topics/'+b.dataset.delTopic,'删除这个阅读专题？'))return;d=await api('/discoveries');notice('已删除该阅读专题。');render(current)}));
$$('[data-attach-report]').forEach(b=>b.onclick=action(()=>attachReport(b.dataset.attachReport)));
$$('[data-del-report]').forEach(b=>b.onclick=action(async()=>{if(!await remove('/api/reports/'+b.dataset.delReport,'删除这份分析报告？'))return;d=await api('/discoveries');notice('已删除该报告。');render(current)}));
$$('[data-del-job]').forEach(b=>b.onclick=action(async()=>{if(!await remove('/api/jobs/'+b.dataset.delJob,'删除这条任务记录？'))return;jobs=(await api('/jobs')).jobs;notice('已删除该任务记录。');render(current)}));
const clear=$('#clear-history');if(clear)clear.onclick=action(async()=>{if(!await remove('/api/history','清空全部偶遇记录？收藏、笔记与报告不受影响。'))return;d=await api('/discoveries');notice('已清空偶遇记录。');render(current)});
};
const render=tab=>{current=tab;let html='';
if(tab==='history')html=d.history.filter(h=>h.kind==='draw').map(h=>`<div class="record-row"><div><p>${esc(title(h.paper_key))}</p><small>${esc(new Date(h.created).toLocaleString('zh-CN'))} · ${esc(({random:'全库随机',collection:'分类抽取',forgotten:'遗忘抽取',distant:'跨界抽取',related:'关联抽取'})[h.payload.mode]||'抽卡')}</small></div><span class="row-actions"><button data-open="${esc(h.paper_key)}">再次探索 →</button><button class="danger" data-del-event="${esc(h.id)}">删除</button></span></div>`).join('');
if(tab==='favorites')html=d.feedback.filter(f=>f.favorite||f.read).map(f=>`<div class="record-row"><div><p>${esc(title(f.paper_key))}</p><small>${f.favorite?'★ 已收藏':''} ${f.read?'✓ 已读':'未标记已读'}</small></div><span class="row-actions"><button data-open="${esc(f.paper_key)}">打开 →</button><button class="danger" data-del-feedback="${esc(f.paper_key)}">删除</button></span></div>`).join('');
if(tab==='notes')html=d.feedback.filter(f=>f.note).map(f=>`<div class="record-row"><div><p>${esc(title(f.paper_key))}</p><div class="note-preview">${esc(f.note)}</div></div><span class="row-actions"><button data-open="${esc(f.paper_key)}">继续记录 →</button><button class="danger" data-del-feedback="${esc(f.paper_key)}">删除</button></span></div>`).join('');
if(tab==='topics')html=d.topics.map(t=>`<div class="record-row"><div><p>${esc(t.name)}</p><small>${t.paper_keys.length} 篇文献 · ${esc(new Date(t.updated).toLocaleDateString('zh-CN'))}</small></div><span class="row-actions"><button data-topic="${esc(t.id)}">载入速刷 →</button><button class="danger" data-del-topic="${esc(t.id)}">删除</button></span></div>`).join('');
if(tab==='reports')html=d.reports.map(r=>`<div class="record-row"><div><p>${r.kind==='batch'?'批量速刷':'单篇探索'} · ${esc(title(r.paper_keys[0]))}${r.paper_keys.length>1?' 等 '+r.paper_keys.length+' 篇':''}</p><small>${esc(new Date(r.created).toLocaleString('zh-CN'))}</small></div><span class="row-actions"><button data-report="${esc(r.id)}">阅读报告 →</button><button class="danger" data-del-report="${esc(r.id)}">删除</button></span></div>`).join('');
if(tab==='jobs')html=jobs.map(j=>`<div class="record-row"><div><p>${j.kind==='batch'?'批量速刷':'单篇探索'} · ${esc(j.progress||j.status)}</p><small>${esc(new Date(j.created).toLocaleString('zh-CN'))}${j.error?' · '+esc(j.error):''}</small></div><span class="row-actions"><button data-job="${esc(j.id)}">查看结果 →</button><button class="danger" data-del-job="${esc(j.id)}">删除</button></span></div>`).join('');
const tools=tab==='history'?'<div class="record-tools"><button id="clear-history" class="link-button">清空全部偶遇记录</button></div>':'';
$('#records').innerHTML=html?html+tools:empty(tab==='history'?'这里还没有记录。去发现页抽一篇，或建立一个阅读集合。':'这里还没有记录。');
bind()};
$$('[data-record]').forEach(b=>b.onclick=async()=>{$$('[data-record]').forEach(x=>x.classList.toggle('active',x===b));d=await api('/discoveries');jobs=(await api('/jobs')).jobs;render(b.dataset.record)});render('history');}
async function renderJournals(){$('#content').innerHTML=intro('JOURNAL WATCH','在熟悉的期刊里，等新问题出现','订阅公共 RSS，或用 ISSN 获取 Crossref 最新目录。选中值得留下的条目，工具会把它带进 Zotero 并写清来路。')+`<section class="box"><h2>添加期刊订阅</h2><div class="fields-row"><label class="field">期刊名称<input id="journal-name" type="text" placeholder="例如：Journal of Example Studies"></label><label class="field">RSS / Atom 地址<input id="journal-url" type="text" placeholder="https://…"></label><label class="field small">或 ISSN<input id="journal-issn" type="text" placeholder="0000-0000"></label><button id="subscribe" class="primary">添加订阅</button></div><p class="helper">按需刷新，15 分钟内复用目录缓存。官方目录受保护时，请提供公开 RSS 或 ISSN；不自动下载全文。</p><div id="subscriptions"></div></section><section id="journal-shelf"></section><section id="journal-results"></section>`;const renderSubs=async()=>{const data=await api('/subscriptions');$('#subscriptions').innerHTML=data.subscriptions.map(s=>`<div class="subscription-row"><div>${esc(s.name)}<small>${esc(s.url||'ISSN '+s.issn)}</small></div><button class="secondary" data-refresh-sub="${esc(s.id)}">获取最新目录 ↻</button></div>`).join('')||empty('还没有订阅。添加一本经常关心的期刊。');$$('[data-refresh-sub]').forEach(b=>b.onclick=action(async()=>{$('#journal-results').innerHTML='<p class="loading"><span class="spinner"></span>读取期刊目录…</p>';const value=await api('/subscriptions/'+b.dataset.refreshSub+'/refresh',{});const items=value.items;const translations={};const kept={};$('#journal-results').innerHTML=`<section class="box"><div class="report-heading"><h2>最新论文目录 · ${items.length} 篇</h2><span class="heading-actions"><button id="journal-translate" class="secondary">AI 翻译标题与摘要</button><button id="journal-to-batch" class="secondary">将前 10 篇送入速刷 ↗</button></span></div><p class="helper">目录时间：${esc(new Date(value.fetched_at*1000).toLocaleString('zh-CN'))}${value.cached?' · 已使用缓存':''}。翻译按当前筛选的条目进行，每次最多 20 条，原文始终保留。</p><div class="fields-row"><label class="field">期号筛选<input id="watch-issue" type="text" placeholder="选填；仅筛选已返回目录"></label><label class="field">起始日期<input id="watch-from" type="text" placeholder="如 2026-01-01"></label><label class="field">结束日期<input id="watch-to" type="text" placeholder="如 2026-12-31"></label><label class="field">存放到 Zotero 的合集<input id="watch-collection" type="text" list="zotero-collections" placeholder="留空则按期刊名新建"></label><datalist id="zotero-collections">${collectionOptions().replace(/<option value="">.*?<\/option>/s,'')}</datalist></div><div id="watch-list"></div></section>`;let visible=items;const renderItems=()=>{visible=items.filter(p=>(!$('#watch-issue').value||String(p.issue||'')===$('#watch-issue').value)&&(!$('#watch-from').value||p.date>=$('#watch-from').value)&&(!$('#watch-to').value||p.date<=$('#watch-to').value));$('#watch-list').innerHTML=visible.map(p=>{const tr=translations[p.external_id];return `<article class="paper-card"><div class="meta">${esc(p.date||'日期未提供')} · ${esc(p.source)} · ${esc(coverageName(p.coverage))}${p.issue?' · 第 '+esc(p.issue)+' 期':''}</div><h3>${esc(p.title)}</h3>${tr?`<div class="translation"><p class="translation-label">AI 翻译</p><p class="translated-title">${esc(tr.title||p.title)}</p>${tr.abstract?`<p class="translated-abstract">${esc(tr.abstract)}</p>`:''}</div>`:''}<p class="abstract-full">${esc(p.abstract||'目录未提供摘要。')}</p><div class="journal-actions">${p.url?`<a class="link-button" href="${esc(p.url)}" target="_blank" rel="noopener">期刊原文 ↗</a>`:''}<button class="link-button" data-external="${esc(p.external_id)}">+ 加入速刷</button><button class="link-button" data-journal-ai="${esc(p.external_id)}">AI 概览</button><button class="link-button" data-journal-related="${esc(p.external_id)}">查本地语义关联</button>${p.doi?`<button class="link-button" data-import="${esc(p.external_id)}">存入 Zotero</button>`:'<span class="coverage">无 DOI，无法存入 Zotero</span>'}</div></article>`}).join('')||empty('返回目录中没有匹配条目。');$$('[data-external]').forEach(x=>x.onclick=()=>{const p=items.find(i=>i.external_id===x.dataset.external);if(!state.external.some(i=>i.external_id===p.external_id))state.external.push(p);notice('已加入外部速刷集合。分析仅使用目录提供的摘要或元数据。')});$$('[data-import]').forEach(x=>x.onclick=action(async()=>{const p=items.find(i=>i.external_id===x.dataset.import);const tr=translations[p.external_id];const collection=$('#watch-collection').value.trim();if(!confirm('把这篇存入 Zotero？\n\n'+p.title+'\nDOI: '+p.doi+'\n\n去向：'+(collection||'按期刊名新建合集')+'\n\n工具会写入来源标签、合集归属和一条说明来路的笔记。'))return;const result=await api('/deposit',{external_id:p.external_id,title:p.title,journal:p.journal||'',doi:p.doi,date:p.date||'',url:p.url||'',abstract:p.abstract||'',source:p.source||'',collection:collection,reason:'',translated_title:tr?tr.title:'',subscription:b.dataset.refreshSub});const parts=[];parts.push(result.created?'已新建条目':'条目已在库中');parts.push('key '+result.item_key);if(result.collection_added)parts.push('已放入合集');if(result.extra_written)parts.push('已写入来源行');if(result.notes_written.length)parts.push('已写入来源笔记');notice(parts.join('，')+'。'+result.warning);await renderShelf()}));$$('[data-journal-related]').forEach(x=>x.onclick=action(async()=>{const p=items.find(i=>i.external_id===x.dataset.journalRelated);const result=await api('/semantic?'+new URLSearchParams({q:p.title,limit:5}));$('#journal-related-results').innerHTML=result.papers.map(card).join('')||empty('暂无关联结果。');bindCards($('#journal-related-results'))}));$$('[data-journal-ai]').forEach(x=>x.onclick=action(()=>{const p=items.find(i=>i.external_id===x.dataset.journalAi);return startAnalysis({external:[p]},'#journal-job','#journal-report',{scope:'journal'})}));};
$('#journal-to-batch').onclick=()=>{visible.slice(0,10).forEach(p=>{if(!state.external.some(i=>i.external_id===p.external_id))state.external.push(p)});location.hash='batch'};
$('#journal-translate').onclick=action(async()=>{const consent=$('#cloud-consent');if(!consent||!consent.checked)throw Error('请先勾选下方的发送确认框，再开始翻译。');const targets=visible.filter(p=>p.title||p.abstract).slice(0,20);if(!targets.length)throw Error('当前筛选下没有可翻译的条目。');const button=$('#journal-translate');button.disabled=true;button.innerHTML='<span class="spinner"></span>翻译中';try{const result=await api('/translate',{items:targets.map(p=>({external_id:p.external_id,title:p.title,abstract:p.abstract||''})),allow_cloud:true});let done=0;result.items.forEach(row=>{if(row.status==='translated'&&(row.title||row.abstract)){translations[row.external_id]=row;done++}});renderItems();notice(`已翻译 ${done} 条。${result.cached?`其中 ${result.cached} 条来自缓存。`:''}${(result.warnings||[]).join(' ')}`)}finally{const btn=$('#journal-translate');if(btn){btn.disabled=false;btn.textContent='AI 翻译标题与摘要'}}});
$('#journal-results').insertAdjacentHTML('beforeend',`<section class="box">${cloudConsent()}<div id="journal-job"></div></section><section id="journal-report"></section><div class="paper-grid" id="journal-related-results"></div>`);['watch-issue','watch-from','watch-to'].forEach(id=>$('#'+id).oninput=renderItems);renderItems();}));};
const renderShelf=async()=>{const data=await api('/picks');const rows=data.picks||[];$('#journal-shelf').innerHTML=rows.length?`<div class="report-heading"><h2>已留下的条目 · ${rows.length}</h2></div><p class="helper">这些条目已经写进 Zotero，并带有来源标签、合集归属和一条说明来路的笔记。</p><div class="shelf-list">${rows.map(p=>`<div class="shelf-row"><div><p>${esc(p.title||p.doi)}</p><small>${esc(p.journal||'')} · ${esc(p.date||'')} · Zotero key ${esc(p.zotero_key||'未知')}</small></div><a class="link-button" href="zotero://select/library/items/${esc(p.zotero_key)}" ${p.zotero_key?'':'hidden'}>在 Zotero 打开 ↗</a></div>`).join('')}</div>`:'';};
$('#subscribe').onclick=action(async()=>{await api('/subscriptions',{name:$('#journal-name').value,url:$('#journal-url').value,issn:$('#journal-issn').value});notice('订阅已添加。');await renderSubs()});await renderSubs();await renderShelf();}
window.addEventListener('hashchange',()=>route().catch(e=>notice(e.message,true)));
$('#connection').onclick=action(async()=>{$('#status-content').textContent='正在检查…';$('#status-dialog').showModal();const status=await api('/status');$('#status-content').textContent=JSON.stringify(status,null,2)});$('#close-status').onclick=()=>$('#status-dialog').close();$('#refresh-library').onclick=action(async()=>{await loadLibrary(true);notice('文献库已刷新。');await route()});
(async()=>{try{const bootstrap=await api('/bootstrap');state.token=bootstrap.token;state.ai=bootstrap.ai;applyVocabulary(bootstrap.vocabulary);$('#content').innerHTML='<p class="loading"><span class="spinner"></span>连接 Zotero，读取文献与合集…</p>';await loadLibrary();await route()}catch(error){notice(error.message+'（'+(error.stack||'').split('\n')[1]+'）',true);console.error('[Paper Roulette] 启动失败',error);$('#content').innerHTML=empty('页面没有加载完：'+error.message)}})();

/* ---------------------------------------------------------------- bridge lab */

const BRIDGE_VERDICTS=[['structural_correspondence','结构对应'],['functional_analogy','功能类比'],
  ['surface_only','表面相似但不可直接迁移'],['insufficient_evidence','缺少证据'],
  ['counterexample_found','已发现反例，不建议迁移']];
const BRIDGE_TRANSFORMS=[['unchanged','保持不变'],['concept_substituted','概念替换'],
  ['scale_shifted','尺度转换'],['relations_added_or_removed','增加或删除关系'],
  ['needs_redefinition','需要重新定义'],['not_transferable','无法迁移']];
const BRIDGE_STATUS=[['pending','待验证'],['supported','已验证'],['refuted','已否定']];
const BRIDGE_SLOTS=[['input','输入'],['agent','主体'],['process','处理过程'],['state','中间状态'],
  ['constraint','约束'],['output','输出'],['feedback','反馈']];

function bridgePaperChips(keys,titles){
  return keys.map((key,index)=>`<span class="chip">${esc((titles&&titles[key])||key)}${titles&&titles[key]?'':` · ${esc(key)}`}</span>`).join('');
}

/* ---------------------------------------------------------- bridge workspace */

// The vocabulary of an exploration, from ADR-011.
const BRIDGE_KINDS=[['structural_similarity','结构相似'],['mechanism_transfer','机制迁移'],
  ['method_transfer','方法迁移'],['scale_shift','尺度转换'],['concept_conflict','概念冲突'],
  ['reverse_transfer','反向迁移（负面类比）']];
const BRIDGE_EVIDENCE=[['evidence_backed','有原文证据'],['partially_supported','部分支持'],
  ['analogy','目前主要是结构类比'],['speculative','尚待验证的构想'],['challenged','已发现反例或重要限制']];
const BRIDGE_VERDICT_LABELS={supported:'结构对应',functional_analogy:'功能类比',
  surface_only:'表面相似但不可直接迁移',insufficient_evidence:'缺少证据',
  counterexample_found:'已发现反例，不建议迁移'};
const BRIDGE_TRANSFORM_LABELS={unchanged:'保持不变',concept_substituted:'概念替换',
  scale_shifted:'尺度转换',relations_added_or_removed:'增加或删除关系',
  needs_redefinition:'需要重新定义',not_transferable:'无法迁移'};
const BRIDGE_NODE_TYPES=[['paper','论文'],['theory','理论'],['concept','概念'],
  ['method','方法'],['question','研究问题'],['corpus','研究集合'],['hypothesis','假设']];
const BRIDGE_EDGE_TYPES=[['similar','相似'],['contains','包含'],['supports','支持'],
  ['conflicts','冲突'],['transfers','迁移'],['transforms','转化'],
  ['causal','因果机制关联'],['unverified','尚待验证的联系']];

function bridgeKindLabel(kind){return (BRIDGE_KINDS.find(k=>k[0]===kind)||[,kind||''])[1];}
function bridgeEvidenceLabel(status){return (BRIDGE_EVIDENCE.find(k=>k[0]===status)||[,status||''])[1];}
function bridgeStatusClass(status){return ({evidence_backed:'strong',partially_supported:'partial',
  analogy:'weak',speculative:'weak',challenged:'challenged'})[status]||'weak';}

async function renderBridgeWorkspace(){
  const host=$('#bridge-workspace');
  if(!host)return;
  const sessions=(await api('/bridge-sessions')).sessions||[];
  if(!sessions.length){
    host.innerHTML=`<div class="workspace-empty"><p class="helper">还没有探索会话。</p>
      <p class="helper">放几份材料进来——两篇论文、两个研究集合，或者一个关键词——然后问「这两边可能有什么联系」。不需要先想清楚假设。</p>
      <button id="bridge-new-session" class="primary">＋ 开一次探索</button></div>`;
    $('#bridge-new-session').onclick=action(async()=>{
      const created=await api('/bridge-sessions',{seeds:[],blank:true});
      // The id has to be kept: without it the workspace falls back to the
      // first session in the list, which is nothing when the list is
      // empty.
      state.bridgeSessionId=created.id;

      setHashQuery(new URLSearchParams({session:created.id}));      notice('已开一个空会话。往材料架里放东西吧。');
      await renderBridgeWorkspace();
    });
    return;
  }
  // A link may name the session to open.
  const named=hashQuery().get('session');
  if(named&&sessions.some(s=>s.id===named))state.bridgeSessionId=named;
  if(!sessions.some(s=>s.id===state.bridgeSessionId))state.bridgeSessionId=sessions[0]?sessions[0].id:'';
  if(!state.bridgeSessionId){
    host.innerHTML='<div class="workspace-empty"><p class="helper">没有可打开的探索会话。</p></div>';
    return;
  }
  const session=await api('/bridge-sessions/'+state.bridgeSessionId);
  const suggestions=session.suggestions||[];
  const summary=session.summary||{by_kind:{},by_status:{},total:0};
  const corpora=(await api('/corpora')).corpora||[];
  const corpusOptions=corpora.map(row=>`<option value="${esc(row.corpus_id||row.id)}">${esc(row.name||'未命名')}（${row.member_count||0} 篇）</option>`).join('');

  host.innerHTML=`<div class="bridge-columns">
    <section class="bridge-shelf">
      <h3>材料架</h3>
      <div class="fields-row"><label class="field small">源领域材料<select id="bridge-shelf-source"><option value="">选一个研究集合</option>${corpusOptions}</select></label>
      <label class="field small">目标领域材料<select id="bridge-shelf-target"><option value="">选一个研究集合</option>${corpusOptions}</select></label></div>
      <div class="bridge-shelf-items" id="bridge-shelf-items"></div>
      <p class="helper">材料可以是论文、关键词或研究集合。选好两边，再问「可能有什么联系」。</p>
      <div class="bridge-actions"><button id="bridge-ask" class="primary">问：可能有什么联系</button>
      <button id="bridge-add-corpus" class="secondary">＋ 把集合放进材料架</button></div>
      <p class="helper" id="bridge-job-note"></p>
    </section>
    <section class="bridge-desk">
      <h3>探索桌面</h3>
      <div class="bridge-graph" id="bridge-graph"><p class="helper">图的节点是论文、概念、方法与假设；边是它们之间的关系。</p></div>
      <div class="bridge-branches">
        <h4>分支</h4>
        <div id="bridge-branches"></div>
        <button id="bridge-new-branch" class="link-button" disabled>在图上点一个节点，再开分支</button>
      </div>
      <div class="bridge-nodes">
        <h4>节点</h4>
        <div id="bridge-node-list"></div>
        <button id="bridge-add-node" class="link-button">＋ 加一个节点</button>
      </div>
      <div class="bridge-edges">
        <h4>关系</h4>
        <div id="bridge-edge-list"></div>
        <button id="bridge-add-edge" class="link-button">＋ 加一条关系</button>
      </div>
    </section>
    <section class="bridge-assistant">
      <h3>可能联系</h3>
      <div class="bridge-summary">${Object.entries(summary.by_kind||{}).map(([kind,count])=>`<span class="tiny-tag">${esc(bridgeKindLabel(kind))} ${count}</span>`).join('')||'<span class="tiny-tag">还没有</span>'}</div>
      <div id="bridge-suggestions">${suggestions.map(suggestionCard).join('')||'<p class="helper">问一次，就会有若干条可能的联系出现。每条都带着它的证据状态。</p>'}</div>
    </section>
  </div>`;

  // --- the shelf -----------------------------------------------------------
  const renderShelf=async()=>{
    const host2=$('#bridge-shelf-items');
    const seeds=session.seeds||[];
    if(!seeds.length){host2.innerHTML='<p class="helper">材料架是空的。</p>';return;}
    const library=state.papers||[];
    host2.innerHTML=seeds.map(key=>{
      const paper=library.find(p=>p.key===key);
      return `<div class="shelf-item"><span>${esc(paper?paper.title:key)}</span>
        <button class="link-button" data-remove-seed="${esc(key)}">移除</button></div>`;
    }).join('');
    host2.querySelectorAll('[data-remove-seed]').forEach(button=>button.onclick=action(async()=>{
      const next=(session.seeds||[]).filter(k=>k!==button.dataset.removeSeed);
      await api('/bridge-sessions/'+state.bridgeSessionId,{seeds:next},'PATCH');
      await renderBridgeWorkspace();
    }));
  };
  await renderShelf();

  $('#bridge-add-corpus').onclick=action(async()=>{
    const source=$('#bridge-shelf-source').value;
    const target=$('#bridge-shelf-target').value;
    if(!source&&!target){notice('先选一个研究集合。');return;}
    const corpusIds=[source,target].filter(Boolean);
    const created=await api('/bridge-sessions',{corpus_ids:corpusIds,title:'新的探索'});
    state.bridgeSessionId=created.id;

    setHashQuery(new URLSearchParams({session:created.id}));    notice('已把材料放进新的探索会话。');
    await renderBridgeWorkspace();
  });

  $('#bridge-ask').onclick=action(async()=>{
    const note=$('#bridge-job-note');
    const source=$('#bridge-shelf-source').value;
    const target=$('#bridge-shelf-target').value;
    if(!source&&!target&&!(session.seeds||[]).length){notice('先放点材料：选一个研究集合，或加几篇论文。');return;}
    note.textContent='正在找……';
    const started=await api('/bridge-sessions/'+state.bridgeSessionId+'/explore',{
      source_corpus_id:source||'',target_corpus_id:target||'',count:5});
    watchJob(started.job_id,'#bridge-job-note','#bridge-suggestions',null,async()=>{
      note.textContent='';
      await renderBridgeWorkspace();
    });
  });

  // --- the graph -----------------------------------------------------------
  // A branch is a line of exploration: a node it came from, what it
  // is pursuing, and the nodes that belong to it. The nodes and the
  // edges are shared with the graph — a branch is a label on part of
  // them. This is the part of an exploration that a list of nodes
  // throws away: "and then I went a different way".
  const renderBranches=()=>{
    const host=$('#bridge-branches');
    if(!host)return;
    const branches=session.branches||[];
    const nodes=session.nodes||[];
    if(!branches.length){
      host.innerHTML='<p class="helper">还没有分支。分支是探索的另一条线：从某个节点分出去的方向。选一个节点，再「从这里开一条分支」。</p>';
      return;
    }
    host.innerHTML=branches.map((branch,index)=>{
      const members=(branch.nodes||[]).map(id=>{
        const node=nodes.find(n=>n.id===id);
        return node?node.label||node.id:id;
      });
      const from=nodes.find(n=>n.id===branch.from);
      return `<div class="branch">
        <div class="branch-head"><strong>${esc(branch.title||'未命名分支')}</strong>
          <button class="link-button" data-del-branch="${index}">删掉</button></div>
        ${from?`<p class="branch-from">从「${esc(from.label||from.id)}」分出</p>`:''}
        ${branch.note?`<p class="branch-note">${esc(branch.note)}</p>`:''}
        ${members.length?`<div class="branch-members">${members.map(m=>`<span class="branch-member">${esc(m)}</span>`).join('')}</div>`:''}
      </div>`;
    }).join('');
    host.querySelectorAll('[data-del-branch]').forEach(button=>button.onclick=action(async()=>{
      const index=Number(button.dataset.delBranch);
      const next=(session.branches||[]).filter((_,i)=>i!==index);
      await api('/bridge-sessions/'+state.bridgeSessionId,{branches:next},'PATCH');
      await renderBridgeWorkspace();
    }));
  };
  
  const renderGraph=()=>{
    const nodes=session.nodes||[];
    const edges=session.edges||[];
    const host2=$('#bridge-graph');
    if(!window.BridgeGraph){host2.innerHTML='<p class="helper">图谱模块没有加载。</p>';return;}
    if(!nodes.length&&!edges.length){
      host2.innerHTML='<p class="helper">图的节点是论文、概念、方法与假设；边是它们之间的关系。</p>';
    }else{
      // The drawing places the nodes the reader has not arranged, and
      // leaves the ones they have. A node can be dragged, and where it
      // lands is kept with the session.
      BridgeGraph.draw(host2,nodes,edges,{
        width:640,height:420,
        onSelect:(id)=>{
          const node=(session.nodes||[]).find(n=>n.id===id);
          if(!node)return;
          // A node can be the start of a branch — that is what ADR-011
          // means by "the reader can keep exploring from any node".
          state.selectedNode=id;
          const branchButton=document.getElementById('bridge-new-branch');
          if(branchButton){
            branchButton.disabled=false;
            branchButton.textContent='从这里开一条分支';
          }
          notice('节点：'+(node.label||id)+'。可以把它放进一条分支，或从这里开一条。');
        },
        onMove:async(id,position)=>{
          const next=(session.nodes||[]).map(n=>n.id===id?Object.assign({},n,{x:position.x,y:position.y}):n);
          await api('/bridge-sessions/'+state.bridgeSessionId,{nodes:next},'PATCH');
        },
      });
    }
    // Each node is paired with the edge that leaves it, if there is one.
    // A node that has just been added has none, which is the normal state
    // rather than an error.
    $('#bridge-node-list').innerHTML=nodes.map(node=>{
      const edge=edges.find(e=>e.from===node.id)||{};
      return `<div class="graph-row"><span class="graph-node" data-node="${esc(node.id)}">${esc(node.label||node.id)}</span>
      <select data-edge-type="${esc(node.id)}">${BRIDGE_EDGE_TYPES.map(([value,label])=>`<option value="${value}"${edge.type===value?' selected':''}>${label}</option>`).join('')}</select>
      <input type="text" data-edge-to="${esc(node.id)}" placeholder="连到哪个节点" value="${esc(edge.to||'')}">
      <button class="link-button" data-save-edge="${esc(node.id)}">存</button>
      <button class="link-button" data-del-node="${esc(node.id)}">删</button></div>`;
    }).join('');
    $('#bridge-edge-list').innerHTML=edges.map(edge=>`<div class="graph-row">${esc(edge.from)} → ${esc(edge.to)}（${esc((BRIDGE_EDGE_TYPES.find(t=>t[0]===edge.type)||[,edge.type])[1])}）</div>`).join('');
  };
  renderGraph();
  renderBranches();

  $('#bridge-node-list').querySelectorAll('[data-save-edge]').forEach(button=>button.onclick=action(async()=>{
    const from=button.dataset.saveEdge;
    const type=$('#bridge-node-list [data-edge-type="'+from+'"]').value;
    const to=$('#bridge-node-list [data-edge-to="'+from+'"]').value.trim();
    if(!to){notice('写上要连到的节点。');return;}
    const edges=(session.edges||[]).filter(e=>!(e.from===from&&e.to===to));
    edges.push({from,to,type});
    await api('/bridge-sessions/'+state.bridgeSessionId,{edges},'PATCH');
    await renderBridgeWorkspace();
  }));
  $('#bridge-node-list').querySelectorAll('[data-del-node]').forEach(button=>button.onclick=action(async()=>{
    const id=button.dataset.delNode;
    const nodes=(session.nodes||[]).filter(n=>n.id!==id);
    const edges=(session.edges||[]).filter(e=>e.from!==id&&e.to!==id);
    await api('/bridge-sessions/'+state.bridgeSessionId,{nodes,edges},'PATCH');
    await renderBridgeWorkspace();
  }));

  $('#bridge-new-branch').onclick=action(async()=>{
    const from=state.selectedNode||'';
    if(!from){notice('先在图上点一个节点，从那里分出分支。');return;}
    const title=prompt('这条分支 pursue 什么？','');
    if(!title)return;
    const branches=[...(session.branches||[])];
    branches.push({id:'b'+(branches.length+1)+'-'+Date.now().toString(36),
      from,title:title.trim(),note:'',nodes:[]});
    await api('/bridge-sessions/'+state.bridgeSessionId,{branches},'PATCH');
    notice('已开一条分支。');
    await renderBridgeWorkspace();
  });
  
  $('#bridge-add-node').onclick=action(async()=>{
    const label=prompt('节点的名字');
    if(!label)return;
    const type=prompt('类型：'+BRIDGE_NODE_TYPES.map(t=>t[0]).join(' / '),'concept');
    const nodes=[...(session.nodes||[]),{id:'n'+Date.now().toString(36),label:label.trim(),type:(type||'concept').trim()}];
    await api('/bridge-sessions/'+state.bridgeSessionId,{nodes},'PATCH');
    await renderBridgeWorkspace();
  });

  // --- the suggestions -----------------------------------------------------
  // --- the follow-up --------------------------------------------------------
  $('#bridge-suggestions').querySelectorAll('[data-followup-ask]').forEach(button=>button.onclick=action(async()=>{
    const id=button.dataset.followupAsk;
    const select=document.querySelector('[data-followup-question="'+id+'"]');
    const question=select?select.value:'what_would_break_it';
    button.disabled=true;
    button.textContent='正在想…';
    try{
      const started=await api('/bridge-suggestions/'+id+'/followup',{question});
      watchJob(started.job_id,null,null,null,async()=>{
        await renderBridgeWorkspace();
      });
    }catch(error){
      notice(error.message,true);
      button.disabled=false;
      button.textContent='问';
    }
  }));

  // --- the Develop panel ---------------------------------------------------
  $('#bridge-suggestions').querySelectorAll('[data-develop-add]').forEach(button=>button.onclick=action(async()=>{
    const id=button.dataset.developAdd;
    const host=document.querySelector('[data-develop="'+id+'"] .develop-mappings');
    if(!host)return;
    const rows=host.querySelectorAll('.develop-mapping').length;
    const suggestion=(suggestions||[]).find(x=>x.id===id)||{};
    const kind=suggestion.kind||'';
    const starting={
      structural_similarity:'input', mechanism_transfer:'process',
      method_transfer:'process', scale_shift:'constraint',
      concept_conflict:'agent', reverse_transfer:'input',
    }[kind]||'input';
    host.insertAdjacentHTML('beforeend',developMappingRow(rows,starting,kind,suggestion));
  }));

  $('#bridge-suggestions').querySelectorAll('[data-develop-save]').forEach(button=>button.onclick=action(async()=>{
    const id=button.dataset.developSave;
    const suggestion=(suggestions||[]).find(x=>x.id===id)||{};
    const host=document.querySelector('[data-develop="'+id+'"]');
    if(!host)return;
    const mappings=[...host.querySelectorAll('.develop-mapping')].map(row=>{
      const get=(name)=>{const field=row.querySelector('[data-field="'+name+'"]');return field?field.value:'';};
      return {
        source_slot:get('source_slot'), target_slot:get('target_slot'),
        verdict:get('verdict'), transformation:get('transformation'),
        rationale:get('rationale'),
      };
    }).filter(row=>row.rationale.trim()||row.verdict);
    if(!mappings.length){notice('至少写一条对应：源领域的哪一部分，对应目标领域的哪一部分。');return;}
    const created=await api('/bridge-suggestions/'+id+'/promote',{
      title:suggestion.title||'新的跨界线索',
      hypothesis:suggestion.detail||suggestion.title||'',
      mappings,
    });
    notice('已存为正式线索：'+created.title);
    await renderBridges();
  }));

  $('#bridge-suggestions').querySelectorAll('[data-keep-suggestion]').forEach(button=>button.onclick=action(async()=>{
    const id=button.dataset.keepSuggestion;
    const current=(suggestions.find(x=>x.id===id)||{}).notes||'';
    await api('/bridge-suggestions/'+id,{notes:current?(current+'（已保留）'):'（已保留）'},'PATCH');
    notice('已保留。');
    await renderBridgeWorkspace();
  }));
  $('#bridge-suggestions').querySelectorAll('[data-promote-suggestion]').forEach(button=>button.onclick=action(async()=>{
    const id=button.dataset.promoteSuggestion;
    const suggestion=suggestions.find(x=>x.id===id)||{};
    const title=suggestion.title||'新的跨界线索';
    const hypothesis=suggestion.detail||title;
    const created=await api('/bridge-suggestions/'+id+'/promote',{title,hypothesis});
    notice('已提升为正式线索：'+created.title);
    state.bridgeSessionId=state.bridgeSessionId;
    await renderBridges();
  }));
  $('#bridge-suggestions').querySelectorAll('[data-del-suggestion]').forEach(button=>button.onclick=action(async()=>{
    await api('/bridge-suggestions/'+button.dataset.delSuggestion,{},'DELETE');
    await renderBridgeWorkspace();
  }));
  $('#bridge-suggestions').querySelectorAll('[data-challenge-suggestion]').forEach(button=>button.onclick=action(async()=>{
    const id=button.dataset.challengeSuggestion;
    button.disabled=true;
    button.textContent='正在检验…';
    try{
      const started=await api('/bridge-suggestions/'+id+'/challenge',{count:4});
      watchJob(started.job_id,null,null,null,async()=>{
        await renderBridgeWorkspace();
      });
    }catch(error){
      notice(error.message,true);
      button.disabled=false;
      button.textContent='检验它';
    }
  }));
  $('#bridge-suggestions').querySelectorAll('[data-set-status]').forEach(select=>select.onchange=action(async()=>{
    await api('/bridge-suggestions/'+select.dataset.setStatus,{evidence_status:select.value},'PATCH');
    await renderBridgeWorkspace();
  }));
}

const BRIDGE_FOLLOWUPS=[['what_would_break_it','什么情况下这条联系不成立？'],
  ['which_paper_needed','要检验它，需要读哪一篇？'],
  ['how_different','它和别的联系有什么不同？'],
  ['what_it_assumes','它假定了什么？'],
  ['narrower_version','有没有更弱但仍然成立的版本？']];
const BRIDGE_CHALLENGE_KINDS=[['counterexample','反例'],['alternative_explanation','替代解释'],
  ['boundary','适用边界'],['weaker_version','更弱但仍成立的版本']];
const BRIDGE_CHALLENGE_OUTCOMES={refuted:'迁移不成立',narrowed:'成立，但比原先窄',
  holds:'仍成立',untested:'无法判断（材料不足）'};

function bridgeChallengeKindLabel(kind){return (BRIDGE_CHALLENGE_KINDS.find(k=>k[0]===kind)||[,kind||''])[1];}

function challengeCard(suggestion){
  const findings=suggestion.findings||[];
  const outcome=suggestion.challenge_outcome||'';
  const challenged=!!suggestion.challenged;
  const outcomeClass={refuted:'refuted',narrowed:'narrowed',holds:'holds',untested:'untested'}[outcome]||'';
  return `<div class="challenge ${challenged?'done':''}">
    <div class="challenge-head">
      <span class="challenge-label">检验</span>
      ${challenged?`<span class="challenge-outcome ${esc(outcomeClass)}">${esc(BRIDGE_CHALLENGE_OUTCOMES[outcome]||outcome||'—')}</span>`
        :'<span class="helper">还没有被检验过。</span>'}
    </div>
    ${suggestion.challenge_summary?`<p class="challenge-summary">${esc(suggestion.challenge_summary)}</p>`:''}
    ${findings.length?`<div class="finding-list">${findings.map(finding=>`
      <div class="finding ${finding.established?'established':''}">
        <div class="finding-head"><span class="finding-kind">${esc(bridgeChallengeKindLabel(finding.kind))}</span>
          ${finding.established?'':'<span class="finding-unproven" title="没有拿出材料里的引文，所以这条没有被证实">未证实</span>'}</div>
        <strong>${esc(finding.title||'')}</strong>
        <p>${esc(finding.detail||'')}</p>
        ${finding.boundary?`<p class="finding-boundary">边界：${esc(finding.boundary)}</p>`:''}
        ${(finding.quotes||[]).length?`<div class="finding-quotes">${finding.quotes.map(q=>`<blockquote>${esc(q)}</blockquote>`).join('')}</div>`:''}
      </div>`).join('')}</div>`:''}
  </div>`;
}

function followupPanel(suggestion){
  // Asking about a suggestion. The answers are kept beside the
  // suggestion: a question asked and an answer thrown away is a question
  // not asked. An answer that could not be shown against the material
  // says so — which is different from an answer that was not given.
  const answers=suggestion.followups||[];
  return `<div class="followup" data-followup="${esc(suggestion.id)}">
    <div class="develop-head"><strong>问它一句</strong>
      <select data-followup-question="${esc(suggestion.id)}">
        ${BRIDGE_FOLLOWUPS.map(([value,label])=>`<option value="${value}">${esc(label)}</option>`).join('')}
      </select>
      <button class="link-button" data-followup-ask="${esc(suggestion.id)}">问</button>
    </div>
    ${answers.length?`<div class="followup-answers">${answers.map(answer=>`
      <div class="followup-answer${answer.sufficient?'':' thin'}">
        <div class="followup-question">${esc(answer.question_label||answer.question||'')}</div>
        <p>${esc(answer.answer||'')}</p>
        ${answer.quotes&&answer.quotes.length?`<div class="finding-quotes">${answer.quotes.map(q=>`<blockquote>${esc(q)}</blockquote>`).join('')}</div>`:''}
        ${answer.sufficient?'':'<span class="finding-unproven">材料不足以支持这个回答</span>'}
      </div>`).join('')}</div>`:''}
  </div>`;
}

function developPanel(suggestion){
  // The Develop stage: turning a suggestion into a formal bridge. The
  // mapping rows are the same ones the manual form uses, so the work
  // happens in one place. What is different is that the reader arrives
  // here from a suggestion, and the suggestion already says what kind of
  // contact it is — so the first row starts at the slot that kind points
  // at.
  const kind=suggestion.kind||'';
  const starting={
    structural_similarity:'input', mechanism_transfer:'process',
    method_transfer:'process', scale_shift:'constraint',
    concept_conflict:'agent', reverse_transfer:'input',
  }[kind]||'input';
  const sourceRefs=(suggestion.source_refs||[]).map(k=>`<span class="develop-ref">${esc(k)}</span>`).join('');
  const targetRefs=(suggestion.target_refs||[]).map(k=>`<span class="develop-ref">${esc(k)}</span>`).join('');
  return `<div class="develop" data-develop="${esc(suggestion.id)}">
    <div class="develop-head"><strong>把它正式化</strong>
      <span class="helper">逐格写明：源领域的哪一部分，对应目标领域的哪一部分，迁移究竟改变了什么。</span></div>
    <div class="develop-sides">
      <div><span class="develop-side-label">源</span>${sourceRefs||'<span class="helper">（没有关联文献）</span>'}</div>
      <div><span class="develop-side-label">目标</span>${targetRefs||'<span class="helper">（没有关联文献）</span>'}</div>
    </div>
    <div class="develop-mappings">${developMappingRow(0,starting,kind,suggestion)}</div>
    <div class="develop-actions">
      <button class="link-button" data-develop-add="${esc(suggestion.id)}">＋ 加一条对应</button>
      <button class="secondary" data-develop-save="${esc(suggestion.id)}">存为正式线索</button>
    </div>
  </div>`;
}

function developMappingRow(index,starting,kind,suggestion){
  const slot=(value)=>BRIDGE_SLOTS.map(s=>`<option value="${s[0]}"${s[0]===value?' selected':''}>${s[1]}</option>`).join('');
  const verdict=(value)=>BRIDGE_VERDICTS.map(s=>`<option value="${s[0]}"${s[0]===value?' selected':''}>${s[1]}</option>`).join('');
  const transform=(value)=>BRIDGE_TRANSFORMS.map(s=>`<option value="${s[0]}"${s[0]===value?' selected':''}>${s[1]}</option>`).join('');
  // The suggestion's own transformation and verdict are the starting point:
  // the model said what it thought, and the reader changes it if they
  // disagree.
  const suggestedTransform=(suggestion&&suggestion.transformation)||'';
  const suggestedVerdict=(suggestion&&suggestion.verdict)||'';
  return `<div class="develop-mapping" data-develop-row="${index}">
    <div class="fields-row">
      <label class="field small">源结构<select data-field="source_slot">${slot(starting)}</select></label>
      <label class="field small">目标结构<select data-field="target_slot">${slot(starting)}</select></label>
      <label class="field small">判定<select data-field="verdict">${verdict(suggestedVerdict)}</select></label>
      <label class="field small">变换<select data-field="transformation">${transform(suggestedTransform)}</select></label>
    </div>
    <label class="field small">理由<textarea data-field="rationale" rows="2" placeholder="为什么能这样对应？依据是什么？">${esc((suggestion&&suggestion.detail)||'')}</textarea></label>
  </div>`;
}

function suggestionCard(suggestion){
  return `<article class="suggestion-card" data-suggestion="${esc(suggestion.id)}">
    <div class="suggestion-head"><span class="suggestion-kind">${esc(bridgeKindLabel(suggestion.kind))}</span>
      <span class="evidence-badge ${esc(bridgeStatusClass(suggestion.evidence_status))}">${esc(bridgeEvidenceLabel(suggestion.evidence_status))}</span></div>
    <h4>${esc(suggestion.title||'（无标题）')}</h4>
    <p class="suggestion-detail">${esc(suggestion.detail||'')}</p>
    <div class="suggestion-meta">
      <span>判定：${esc(BRIDGE_VERDICT_LABELS[suggestion.verdict]||suggestion.verdict||'—')}</span>
      <span>迁移：${esc(BRIDGE_TRANSFORM_LABELS[suggestion.transformation]||suggestion.transformation||'—')}</span>
    </div>
    ${suggestion.status_note?`<p class="suggestion-note">${esc(suggestion.status_note)}</p>`:''}
    ${suggestion.notes?`<p class="suggestion-note">${esc(suggestion.notes)}</p>`:''}
    ${challengeCard(suggestion)}
    ${followupPanel(suggestion)}
    ${developPanel(suggestion)}
    <div class="suggestion-actions">
      <label class="field small">证据状态<select data-set-status="${esc(suggestion.id)}">
        ${BRIDGE_EVIDENCE.map(([value,label])=>`<option value="${value}"${suggestion.evidence_status===value?' selected':''}>${label}</option>`).join('')}
      </select></label>
      <button class="secondary" data-challenge-suggestion="${esc(suggestion.id)}">检验它</button>
      <button class="link-button" data-keep-suggestion="${esc(suggestion.id)}">保留</button>
      <button class="secondary" data-promote-suggestion="${esc(suggestion.id)}">提升为正式线索</button>
      <button class="link-button" data-del-suggestion="${esc(suggestion.id)}">删掉</button>
    </div>
  </article>`;
}

async function renderBridges(){
  $('#content').innerHTML=intro('BRIDGE LAB','把一个方法，带到另一个问题上',
    '跨学科探索真正的产出不是「找到一篇远方的论文」，而是一句可被检验的话：某个方法也许可以用在另一个问题上，因为……这里记下这类假设，双方证据与判定都在这里，被否定也保留。')
    +`<section class="box bridge-workspace-box"><h2>工作台</h2>
      <p class="helper">先放材料，再问可能有什么联系。不需要先想清楚假设——探索的记录本身就是结果。</p>
      <div id="bridge-workspace"></div></section>`
    +`<section class="box"><h2>写下一条跨界假设</h2>
      <div class="fields-row"><label class="field">标题<input id="bridge-title" type="text" placeholder="例如：从叙事学的「视角」到计算文学的「叙述结构」"></label>
      <label class="field">假设陈述<textarea id="bridge-hypothesis" rows="3" placeholder="A 的什么方法，也许可以用在 B 的什么问题上，因为……"></textarea></label></div>
      <div class="fields-row"><label class="field">源领域<input id="bridge-source-domain" type="text" placeholder="例如：认知诗学 / 叙事学"></label>
      <label class="field">目标领域<input id="bridge-target-domain" type="text" placeholder="例如：计算文学 / 大模型文本分析"></label></div>
      <div class="fields-row"><label class="field">源领域文献（每行一个 Zotero key 或标题）<textarea id="bridge-source-keys" rows="2" placeholder="ABCD1234"></textarea></label>
      <label class="field">目标领域文献（每行一个 Zotero key 或标题）<textarea id="bridge-target-keys" rows="2" placeholder="EFGH5678"></textarea></label></div>
      <div class="fields-row"><label class="field small">源领域材料<select id="bridge-source-corpus"><option value="">手填（上面）</option></select></label>
      <label class="field small">目标领域材料<select id="bridge-target-corpus"><option value="">手填（上面）</option></select></label></div>
      <p class="helper" id="bridge-corpus-note">选一个研究集合，它里面的文献会作为这一边的材料；也可以直接在上面手填。</p>
      <div class="fields-row"><label class="field small">状态<select id="bridge-status">${BRIDGE_STATUS.map(s=>`<option value="${s[0]}">${s[1]}</option>`).join('')}</select></label>
      <label class="field">备注<input id="bridge-notes" type="text" placeholder="为什么想到这条假设？"></label></div>
      <h3>结构对应</h3>
      <p class="helper">先「拉平」再映射：把源领域的做法拆成输入、主体、处理过程、中间状态、约束、输出、反馈这些不依赖原学科术语的结构，再看它对应目标领域的哪一部分。每一格都要写明判定与变换——迁移究竟改变了什么。</p>
      <div id="bridge-mappings"></div>
      <button id="bridge-add-mapping" class="secondary">＋ 加一条对应</button>
      <p class="helper"><button id="bridge-save" class="primary">保存这条假设</button></p>
      <div id="bridge-form-warnings"></div></section>
      <section id="bridge-list"></section>`;

  const mappingRow=(index)=>`<div class="bridge-mapping" data-index="${index}">
    <div class="fields-row"><label class="field small">源结构<select data-field="source_slot">${BRIDGE_SLOTS.map(s=>`<option value="${s[0]}">${s[1]}</option>`).join('')}</select></label>
    <label class="field small">目标结构<select data-field="target_slot">${BRIDGE_SLOTS.map(s=>`<option value="${s[0]}">${s[1]}</option>`).join('')}</select></label>
    <label class="field small">判定<select data-field="verdict">${BRIDGE_VERDICTS.map(s=>`<option value="${s[0]}">${s[1]}</option>`).join('')}</select></label>
    <label class="field small">变换<select data-field="transformation">${BRIDGE_TRANSFORMS.map(s=>`<option value="${s[0]}">${s[1]}</option>`).join('')}</select></label></div>
    <label class="field small">理由<textarea data-field="rationale" rows="2" placeholder="为什么能这样对应？依据是什么？"></textarea></label></div>`;

  let mappingCount=0;
  const addMapping=()=>{$('#bridge-mappings').insertAdjacentHTML('beforeend',mappingRow(mappingCount++));};
  addMapping();
  $('#bridge-add-mapping').onclick=addMapping;

  $('#bridge-save').onclick=action(async()=>{
    const warnings=$('#bridge-form-warnings');
    warnings.innerHTML='';
    const readKeys=(selector)=>$(selector).value.split(/[\n,，]+/).map(s=>s.trim()).filter(Boolean);
    const mappings=$$('#bridge-mappings .bridge-mapping').map(row=>{
      const get=(name)=>row.querySelector(`[data-field="${name}"]`).value;
      return {source_slot:get('source_slot'),target_slot:get('target_slot'),verdict:get('verdict'),
              transformation:get('transformation'),rationale:row.querySelector('[data-field="rationale"]').value};
    });
    try{
      const saved=await api('/bridges',{title:$('#bridge-title').value,hypothesis:$('#bridge-hypothesis').value,
        source_domain:$('#bridge-source-domain').value,target_domain:$('#bridge-target-domain').value,
        source_keys:readKeys('#bridge-source-keys'),target_keys:readKeys('#bridge-target-keys'),
        source_corpus_id:$('#bridge-source-corpus')?.value||'',target_corpus_id:$('#bridge-target-corpus')?.value||'',
        mappings,status:$('#bridge-status').value,notes:$('#bridge-notes').value});
      notice('已保存：'+saved.title);
      await loadBridges();
    }catch(error){warnings.innerHTML=`<p class="report-warning">${esc(error.message)}</p>`;}
  });

  // The two sides may each be a corpus. The picker is the same one the
  // rest of the application uses.
  try{
    const corpora=(await api('/corpora')).corpora||[];
    for(const side of ['source','target']){
      const select=document.getElementById('bridge-'+side+'-corpus');
      if(!select)continue;
      for(const row of corpora){
        const option=document.createElement('option');
        option.value=row.corpus_id||row.id;
        option.textContent=(row.name||'未命名')+'（'+(row.member_count||0)+' 篇）';
        select.appendChild(option);
      }
      select.onchange=async()=>{
        const note=document.getElementById('bridge-corpus-note');
        if(!select.value){ note.textContent='选一个研究集合，它里面的文献会作为这一边的材料；也可以直接在上面手填。'; return; }
        const detail=await api('/corpora/'+select.value);
        note.textContent=`「${detail.name}」有 ${detail.member_count} 篇（${detail.membership_mode==='live'?'动态':'快照'}）。`;
      };
    }
  }catch(error){ /* no corpora yet; the hand-written keys still work */ }

  await loadBridges();
  await renderBridgeWorkspace();
}

async function loadBridges(){
  const data=await api('/bridges');
  const rows=data.bridges||[];
  $('#bridge-list').innerHTML=rows.length?`<section class="box"><h2>已记录的假设</h2>${rows.map(b=>{
    const verdictBits=Object.entries(b.verdicts||{}).map(([k,n])=>{
      const label=(BRIDGE_VERDICTS.find(v=>v[0]===k)||[k,k])[1];
      return `${label}×${n}`;
    }).join(' · ');
    return `<article class="bridge-card" data-id="${esc(b.id)}">
      <div class="report-heading"><h3>${esc(b.title)}</h3><span class="tiny-tag">${esc(b.status_label||b.status)}</span></div>
      <p class="bridge-hypothesis">${esc(b.hypothesis)}</p>
      <p class="helper">源：${esc(b.source_domain||'未指明')}（${b.source_count} 篇） → 目标：${esc(b.target_domain||'未指明')}（${b.target_count} 篇） · ${b.mapping_count} 条对应${verdictBits?' · '+esc(verdictBits):''}</p>
      <p class="helper">${esc((b.source_titles||[]).filter(Boolean).join(' · '))}</p>
      <p class="helper">${esc((b.target_titles||[]).filter(Boolean).join(' · '))}</p>
      <p class="heading-actions"><button class="secondary" data-bridge-review="${esc(b.id)}">交给批量速刷检验</button>
      <button class="text-button" data-bridge-delete="${esc(b.id)}">删除</button></p></article>`;
  }).join('')}</section>`:empty('还没有跨界假设。从上面写一条开始。');
  $$('[data-bridge-delete]').forEach(button=>button.onclick=action(async()=>{
    if(!confirm('删除这条跨界假设？'))return;
    await api('/bridges/'+button.dataset.bridgeDelete,undefined,'DELETE');
    await loadBridges();
  }));
  $$('[data-bridge-review]').forEach(button=>button.onclick=action(async()=>{
    if(!confirm('这会把这条假设的双方文献送进批量速刷，并向 AI 服务发送原文与引文。继续？'))return;
    const value=await api('/bridges/'+button.dataset.bridgeReview+'/review',{allow_cloud:true});
    notice('已提交检验任务，正在后台运行。');
    location.hash='#batch';
    const jobId=value.job_id;
    if(jobId)window.__bridgeJob=jobId;
  }));
}

/* ---------------------------------------------------------------- word cloud */

// The bubbles are a way in, not a chart: size says how many papers carry the
// word, and picking some turns them into a query.
function renderWordCloud(terms, host){
  if(!host) return;
  if(!terms||!terms.length){
    host.innerHTML='<p class="helper">这个范围内没有可用的词。</p>';
    renderPickedTerms();
    return;
  }
  state.wordTerms=terms;
  const picked=state.pickedTerms||[];
  host.innerHTML=`<div class="word-cloud" id="word-cloud-canvas"></div>
    <p class="helper">共 ${terms.length} 个词；词越大，说明它在越多篇文献里出现过。点词选中，再点取消。</p>`;
  const cloud=host.querySelector('#word-cloud-canvas');
  if(!cloud) return;
  // The library lays the words out itself: it measures each one and
  // finds a place that does not overlap. The DOM route keeps them real
  // elements, so they can be clicked and read.
  if(typeof WordCloud!=='function'){
    cloud.innerHTML='<p class="helper">词云组件没有加载。</p>';
    renderPickedTerms();
    return;
  }
  const counts=terms.map(t=>Number(t.count)||0);
  const max=Math.max(...counts), min=Math.min(...counts);
  const list=terms.map(t=>[t.term,Number(t.count)||0]);
  const drawn=[];
  WordCloud(cloud,{
    list:list,
    // The size carries the count, spread over a readable range.
    weightFactor:function(weight){
      const ratio=(weight-min)/Math.max(1,max-min);
      return 12+22*ratio;
    },
    gridSize:9,
    color:function(word){
      const chosen=picked.includes(word);
      return chosen?'#2f4a1e':(word.length>6?'#6b7359':'#3d4a33');
    },
    fontFamily:'"Microsoft YaHei","PingFang SC","Hiragino Sans GB","Noto Sans CJK SC",sans-serif',
    backgroundColor:'transparent',
    clearCanvas:true,
    drawOutOfBound:false,
    // `shrinkToFit` recurses forever when a word cannot be placed: the
    // weight shrinks but the font size has a floor, so the size never
    // changes and the recursion never ends. A word that does not fit is
    // simply not drawn.
    shrinkToFit:false,
    minSize:11,
    ellipseRatio:0.6,
    minRotation:-Math.PI/2,
    maxRotation:-Math.PI/2,
    rotationSteps:1,
    // A library that is mostly Chinese: a turned Chinese word has its
    // characters turned too, and every one of them costs the reader a
    // tilt of the head. A few turned words keep some texture.
    rotateRatio:0.12,
    hover:function(item){ cloud.style.cursor='pointer'; },
    classes:function(word){ return 'word-bubble'+(picked.includes(word)?' picked':''); },
    // The library fires this once per click on a drawn word. It changes
    // the state and nothing else: redrawing from here would call the
    // handler again, and the page would fill with copies of the cloud.
    click:function(item){
      // State only. Redrawing here would leave the container with the
      // library's click listener plus the new one's, and the next click
      // would run both.
      const term=Array.isArray(item)?item[0]:item.word;
      togglePickedTerm(term);
      scheduleWordCloudRedraw(terms,host);
    },
  });
  // The library puts the words in as spans; make them behave as buttons.
  cloud.querySelectorAll('.word-bubble').forEach(span=>{
    span.setAttribute('role','button');
    span.setAttribute('tabindex','0');
    const term=span.textContent.trim();
    span.title=term+' · '+(terms.find(t=>t.term===term)?.count||0)+' 篇文献';
    span.onclick=event=>{
      // The library's own handler deals with the mouse; it knows which
      // word was clicked. This one serves the keyboard, and stops the
      // event so the two do not both run.
      if(event.detail === 0) return;
      event.stopPropagation();
      togglePickedTerm(term);
      scheduleWordCloudRedraw(terms,host);
    };
    span.onkeydown=event=>{
      if(event.key==='Enter'||event.key===' '){
        event.preventDefault();
        event.stopPropagation();
        togglePickedTerm(term);
        scheduleWordCloudRedraw(terms,host);
      }
    };
  });
  renderPickedTerms();
}

// A redraw scheduled rather than immediate: the library's click handler
// fires while it is still placing words, and redrawing from inside that
// call re-enters the placement.
function scheduleWordCloudRedraw(terms,host){
  if(window.__wordCloudTimer) clearTimeout(window.__wordCloudTimer);
  window.__wordCloudTimer=setTimeout(()=>{
    // The library binds its click handler to the container. Emptying the
    // container first lets its `wordcloudstart` handler remove the
    // listener it added last time; otherwise each redraw leaves one
    // behind and the next click runs them all.
    const cloud=host&&host.querySelector('#word-cloud-canvas');
    if(cloud) cloud.innerHTML='';
    renderWordCloud(terms,host);
  },60);
}
function togglePickedTerm(term){
  state.pickedTerms=state.pickedTerms||[];
  if(state.pickedTerms.includes(term)){
    state.pickedTerms=state.pickedTerms.filter(t=>t!==term);
  }else if(state.pickedTerms.length<20){
    state.pickedTerms.push(term);
  }
}

function renderPickedTerms(){
  const host=$('#word-picked');
  if(!host) return;
  const picked=state.pickedTerms||[];
  host.innerHTML=picked.length
    ? `<span class="helper">已选：</span>${picked.map(t=>`<span class="chip">${esc(t)}<button type="button" data-remove="${esc(t)}" aria-label="移除 ${esc(t)}">×</button></span>`).join('')}`
    : '<span class="helper">还没有点选任何词。</span>';
  host.querySelectorAll('[data-remove]').forEach(button=>button.onclick=()=>{
    state.pickedTerms=(state.pickedTerms||[]).filter(t=>t!==button.dataset.remove);
    renderWordCloud(state.wordTerms||[], $('#word-cloud-host'));
  });
}

async function loadWordCloud(){
  const host=$('#word-cloud-host');
  if(!host) return;
  host.innerHTML='<p class="loading"><span class="spinner"></span>正在读取词汇…</p>';
  try{
    // Ninety words rather than the default hundred and twenty: at a
    // hundred and twenty the box is about 86% full and the words collide.
    const value=await api('/words?limit=90');
    state.pickedTerms=state.pickedTerms||[];
    renderWordCloud(value.terms||[], host);
  }catch(error){
    host.innerHTML=`<p class="report-warning">${esc(error.message)}</p>`;
  }
}

