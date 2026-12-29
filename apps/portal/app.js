'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const state={token:localStorage.getItem('guiyin-token')||'',user:null,profile:null,conversation:null,busy:false,audio:null,voiceJob:0};
document.documentElement.classList.add('text-only');
api('/portal/capabilities').then(data=>{
  if(data.local_text_only===false){
    document.documentElement.classList.remove('text-only');
  }else{
    $('#auto-voice').checked=false;
    $('#chat-input').placeholder='本机文字模式，输入消息…';
  }
}).catch(()=>{});
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function toast(message){$('#toast').textContent=message;$('#toast').classList.add('show');clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('#toast').classList.remove('show'),4000)}
async function api(path,body,method='GET'){const response=await fetch('/api/v1'+path,{method,headers:{...(body?{'Content-Type':'application/json'}:{}),...(state.token?{Authorization:'Bearer '+state.token}:{})},...(body?{body:JSON.stringify(body)}:{})});if(!response.ok){let e=await response.json().catch(()=>({}));if(response.status===401){state.token='';localStorage.removeItem('guiyin-token');state.user=null;updateAccount()}throw Error(e.error?.message|| (typeof e.detail==='string'?e.detail:null)||'操作失败，请稍后重试')}return response.status===204?null:response.json()}
function dialog(html){$('#modal-content').innerHTML=html;if(!$('#modal').open)$('#modal').showModal()}
$('.dialog-close').onclick=()=>$('#modal').close();$('#modal').addEventListener('click',e=>{if(e.target===$('#modal')){const r=$('#modal').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)$('#modal').close()}});
function updateAccount(){$('#account-name').textContent=state.user?.display_name||'登录 / 个人空间';$('.user-avatar').innerHTML=state.profile?.avatar?`<img src="${esc(state.profile.avatar)}" alt="我的头像">`:esc((state.user?.display_name||'你')[0])}
function setMode(on){document.body.classList.toggle('elder-mode',on);$('#mode').setAttribute('aria-pressed',String(on));$('#mode').textContent=on?'返回标准模式':'大字长辈模式';localStorage.setItem('guiyin-elder-mode',String(on));}
setMode(localStorage.getItem('guiyin-elder-mode')==='true');$('#mode').onclick=$('#elder-try').onclick=()=>{setMode(!document.body.classList.contains('elder-mode'));toast(document.body.classList.contains('elder-mode')?'已切换长辈模式：字体和操作按钮已放大':'已切换标准模式')};
async function initUser(){if(!state.token)return;try{state.user=await api('/me');state.profile=await api('/portal/profile');updateAccount()}catch{toast('登录已过期，请重新登录')}}
function login(after){dialog(`<h2>欢迎回到归音</h2><p>登录同一手机号，即可继续使用之前的资料与对话。</p><form id="login-form"><label>手机号码<input id="phone" type="tel" autocomplete="tel" maxlength="30" required placeholder="请输入手机号码"></label><label>验证码<div class="code-row"><input id="sms-code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" required placeholder="6 位验证码"><button type="button" id="get-code">获取验证码</button></div></label><label>你的称呼<input id="nickname" maxlength="80" placeholder="希望小归怎么称呼你？"></label><div id="login-error" class="dialog-error" role="alert"></div><button class="primary">登录归音</button><small>当前为本机演示环境，验证码会在获取后显示。正式上线需配置短信服务。</small></form>`);$('#get-code').onclick=async()=>{try{const r=await api('/auth/sms/request',{phone:$('#phone').value},'POST');if(r.debug_code){$('#sms-code').value=r.debug_code;$('#login-error').textContent='本机演示验证码：'+r.debug_code}else $('#login-error').textContent='验证码已发送至您的手机'}catch(e){$('#login-error').textContent=e.message}};$('#login-form').onsubmit=async e=>{e.preventDefault();try{const r=await api('/auth/sms/verify',{phone:$('#phone').value,code:$('#sms-code').value,display_name:$('#nickname').value||'归音家人'},'POST');state.token=r.access_token;localStorage.setItem('guiyin-token',state.token);await initUser();$('#modal').close();toast('已登录，欢迎回来');if(after)after()}catch(err){$('#login-error').textContent=err.message}}}
function profile(){if(!state.user)return login(profile);const p=state.profile||{};dialog(`<h2>我的个人资料</h2><p>资料会保存到本机数据库，关闭应用后仍保留。</p><form id="profile-form"><label>头像<input type="file" id="avatar-file" accept="image/png,image/jpeg,image/webp"></label><label>称呼<input id="profile-name" value="${esc(state.user.display_name)}" maxlength="80" required></label><label>所在城市<input id="profile-city" value="${esc(p.city)}" maxlength="60"></label><label>个人简介<textarea id="profile-bio" maxlength="300" rows="2">${esc(p.bio)}</textarea></label><button class="primary">保存资料</button></form><button class="secondary" id="my-history">查看对话历史</button><button class="secondary" id="export-data">导出我的数据</button><button class="secondary" id="logout">退出登录</button>`);let avatar=p.avatar||'';$('#avatar-file').onchange=async e=>{let file=e.target.files[0];if(!file)return;if(!['image/png','image/jpeg','image/webp'].includes(file.type))return toast('请选择 PNG、JPEG 或 WebP 图片');if(file.size>5000000)return toast('请选择 5MB 以内的图片');const image=new Image();image.src=URL.createObjectURL(file);await image.decode();const canvas=document.createElement('canvas');canvas.width=canvas.height=256;const ctx=canvas.getContext('2d');const size=Math.min(image.width,image.height);ctx.drawImage(image,(image.width-size)/2,(image.height-size)/2,size,size,0,0,256,256);avatar=canvas.toDataURL('image/jpeg',.82);URL.revokeObjectURL(image.src);toast('头像已选择，保存资料后生效')};$('#profile-form').onsubmit=async e=>{e.preventDefault();try{state.profile=await api('/portal/profile',{name:$('#profile-name').value,city:$('#profile-city').value,bio:$('#profile-bio').value,avatar,elder_mode:document.body.classList.contains('elder-mode')},'PUT');state.user.display_name=state.profile.name;updateAccount();$('#modal').close();toast('资料已保存')}catch(err){toast(err.message)}};$('#my-history').onclick=()=>{$('#modal').close();openChat();history()};$('#export-data').onclick=async()=>{try{const data=await api('/me/export');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.download='归音-我的数据.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}catch(e){toast(e.message)}};$('#logout').onclick=()=>{localStorage.removeItem('guiyin-token');state.token='';state.user=null;state.profile=null;setConversation(null);stopVoice();updateAccount();$('#modal').close();$('#chat-drawer').classList.remove('open');toast('已退出登录')}}
$('#account').onclick=profile;$('#resume').onclick=profile;
function openChat(){if(!state.user)return login(openChat);$('#chat-drawer').classList.add('open');$('#chat-drawer').setAttribute('aria-hidden','false');$('#chat-input').focus()}
$$('[data-chat]').forEach(b=>b.onclick=openChat);$('#chat-close').onclick=()=>{$('#chat-drawer').classList.remove('open');$('#chat-drawer').setAttribute('aria-hidden','true');stopVoice()};
async function showEvidence(message){
  const token=state.token;
  dialog('<h2>本轮检索资料</h2><p>资料仅供核对，回复可能没有采用全部内容。</p><div id="sources" aria-live="polite">正在核对权限…</div>');
  const list=$('#sources');
  $('#modal').addEventListener('close',()=>list.remove(),{once:true});
  try{
    const rows=await api('/conversations/'+message.conversation_id+'/messages/'+message.id+'/evidence');
    if(!list.isConnected||state.token!==token)return;
    list.textContent=rows.length<message.evidence_count?'部分或全部资料已变更或当前不可见。':'';
    for(const row of rows){
      const title=document.createElement('h3'), excerpt=document.createElement('p');
      title.textContent=row.title;
      excerpt.textContent=row.excerpt;
      excerpt.style.whiteSpace='pre-wrap';
      list.style.overflowWrap='anywhere';
      list.append(title,excerpt);
    }
  }catch(error){list.textContent=error.message}
}
function bubble(text,role,message){const div=document.createElement('div');div.className='chat-bubble '+role;div.textContent=text;if(role==='assistant'){const button=document.createElement('button');button.className='bubble-play';button.textContent='▷ 自然语音朗读';button.onclick=()=>speak(text);div.appendChild(button)
  if(message?.provider==='local_transformers' || message?.provider==='local-fallback' || message?.provider==='demo'){
    const note=document.createElement('small');
    note.className='provider-note';
    note.textContent=message.provider==='local_transformers'?'本机推理 · '+message.model:
      message.provider==='demo'?'演示回复':'服务不可用 · 本地提示';
    div.appendChild(note);
  }
  if(message?.evidence_count>0){
    const review=document.createElement('button');
    review.className='bubble-play';
    review.textContent='查看检索资料（'+message.evidence_count+'）';
    review.onclick=()=>showEvidence(message);
    div.appendChild(review);
  }
}$('#chat-messages').appendChild(div);$('#chat-messages').scrollTop=$('#chat-messages').scrollHeight;return div}
function setConversation(row){
  state.conversation=row?.id||null;
  const ended=row?.status==='ended';
  $('#chat-form').style.display=ended?'none':'';
  $('.chat-suggestions').style.display=ended?'none':'';
  $('#chat-input').value='';
  $('#chat-messages').replaceChildren();
}
$('#new-chat').onclick=()=>{setConversation(null);$('#chat-messages').innerHTML='';bubble('我是小归，归音 AI 助手。今天想聊点什么？','assistant')};
async function history(){if(!state.user)return login(history);const token=state.token;try{const rows=await api('/portal/chats');if(token!==state.token)return;dialog('<h2>我的对话历史</h2><p>仅显示当前账号保存的记录。</p><div id="history-list"></div>');if(!rows.length)$('#history-list').textContent='还没有对话，和小归说第一句话吧。';rows.forEach(row=>{const b=document.createElement('button');b.className='secondary';b.textContent=(row.status==='ended'?'已结束 · ':'')+(row.messages.find(m=>m.role==='user')?.text||'新对话').slice(0,25)+' · '+new Date(row.date).toLocaleDateString();b.onclick=()=>{setConversation(row);row.messages.forEach(m=>bubble(m.text,m.role,{...m,conversation_id:row.id}));$('#modal').close();openChat()};$('#history-list').append(b)})}catch(e){toast(e.message)}}$('#chat-history').onclick=history;
$('#chat-form').onsubmit=async e=>{e.preventDefault();if(state.busy)return;const text=$('#chat-input').value.trim();if(!text)return;const token=state.token;state.busy=true;$('#send').disabled=true;$('.chat-welcome')?.remove();bubble(text,'user');$('#chat-input').value='';const wait=bubble('小归正在想一想…','assistant');try{const r=await api('/portal/chat',{text,conversation_id:state.conversation},'POST');if(!wait.isConnected||state.token!==token)return;state.conversation=r.conversation_id;wait.remove();bubble(r.text,'assistant',r);if(r.provider==='demo')toast('当前为演示回复；真实 AI 接口可在后续管理员页面配置');if($('#auto-voice').checked)speak(r.text)}catch(err){if(wait.isConnected&&state.token===token){wait.remove();bubble(err.message,'error')}}finally{state.busy=false;$('#send').disabled=false}};
$('#chat-input').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('#chat-form').requestSubmit()}};
$$('[data-prompt]').forEach(b=>b.onclick=()=>{$('#chat-input').value=b.dataset.prompt;$('#chat-form').requestSubmit()});
function stopVoice(){state.voiceJob++;if(state.audio){state.audio.pause();if(state.audio.src.startsWith('blob:'))URL.revokeObjectURL(state.audio.src);state.audio=null}window.speechSynthesis?.cancel()}
async function speak(text){stopVoice();const job=state.voiceJob;toast('正在准备完整自然语音…');try{const r=await fetch('/api/v1/portal/speech',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+state.token},body:JSON.stringify({text,voice:$('#voice').value})});if(!r.ok)throw Error();const data=await r.blob();if(job!==state.voiceJob)return;state.audio=new Audio(URL.createObjectURL(data));state.audio.onended=()=>{URL.revokeObjectURL(state.audio.src);state.audio=null};await state.audio.play()}catch{if(job!==state.voiceJob)return;toast('自然语音暂不可用，正在使用设备连续朗读');if('speechSynthesis'in window){const utterance=new SpeechSynthesisUtterance(text);utterance.lang='zh-CN';utterance.rate=.92;const voices=speechSynthesis.getVoices();utterance.voice=voices.find(v=>v.lang.startsWith('zh')&&/Natural|Online|Xiaoxiao/.test(v.name))||voices.find(v=>v.lang.startsWith('zh'))||null;speechSynthesis.speak(utterance)}}}$('#stop-voice').onclick=stopVoice;
$('#dictate').onclick=()=>{const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;if(!Recognition)return toast('当前浏览器不支持语音输入，请使用 Edge 或 Chrome');const recognition=new Recognition();recognition.lang='zh-CN';recognition.interimResults=false;recognition.onresult=e=>{$('#chat-input').value+=e.results[0][0].transcript};recognition.onerror=()=>toast('语音输入未能连接，请检查麦克风权限或改用文字');recognition.onend=()=>$('#dictate').textContent='◉ 语音输入';recognition.start();$('#dictate').textContent='正在听，请说话…'};
const guides={family:{title:'一件小事，如何得到回应？',text:'老人向小归表达需求 → 逐项确认要分享的内容 → 家人接收并处理 → 回传处理状态。信息分享始终需要本人确认。',note:'家庭工作台将在首页审批后单独设计，接入已有的家庭、需求与授权接口。'},memory:{title:'把这个家的小事记下来',text:'家人可保存生活习惯、出行安排、喜欢的菜式等家庭资料。小归在对话中检索相关内容，并尊重资料的可见范围。',note:'家庭知识库管理页面将在后续逐页审批中制作。'}};
$$('[data-guide]').forEach(b=>b.onclick=()=>{const g=guides[b.dataset.guide];dialog(`<h2>${g.title}</h2><p>${g.text}</p><small>${g.note}</small><button class="primary" id="guide-chat">先和小归聊聊</button>`);$('#guide-chat').onclick=()=>{$('#modal').close();openChat()}});
const stories=[{title:'午后的花开了',text:'演示角色林阿姨独自在家，想分享楼下花开的见闻。小归用简单的问题回应，让她有机会慢慢讲自己的故事。聊完后，她可以选择把一段话转给女儿，也可以只留给自己。',prompt:'今天楼下的花开了，我想和你聊聊。'},{title:'周末回来吃饭',text:'演示角色陈叔想念在外地工作的孩子。他让小归帮忙整理一句邀请，确认内容后再自己决定发送给谁。家人收到的是明确的心意，而非被动监控得到的信息。',prompt:'我想叫孩子周末回来吃饭，帮我整理一句温暖的话。'},{title:'约好一起散步',text:'演示家庭约好周六上午九点一起散步。生活提醒帮助记住约定，家人通过确认和回应把关心变成行动。此处用于说明产品流程，尚未代表真实试点效果。',prompt:'帮我整理一个周六上午九点和家人一起散步的提醒草稿。'}];
$$('[data-story]').forEach(b=>b.onclick=()=>{const s=stories[+b.dataset.story];dialog(`<h2>${s.title}</h2><p>${s.text}</p><small>虚构演示案例，不含真实用户数据或效果承诺。</small><button class="primary" id="try-story">用这个场景试聊</button>`);$('#try-story').onclick=()=>{$('#modal').close();if(!state.user)return login(()=>{openChat();$('#chat-input').value=s.prompt});openChat();$('#chat-input').value=s.prompt}});
$('#admin-entry').onclick=()=>dialog('<h2>管理员中心</h2><p>管理员账号初始化、人员启停、AI 接口配置与数据库备份的服务已准备。目前可在本机 API 文档中使用管理接口。</p><small>管理员图形界面仍在开发。</small><button class="primary" id="close-review">返回首页</button>'),$('#admin-entry').addEventListener('click',()=>{$('#close-review').onclick=()=>$('#modal').close()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#modal').open)$('#chat-close').click()});
initUser();
