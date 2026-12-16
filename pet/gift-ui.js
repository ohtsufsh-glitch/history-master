import { GIFTS, CATEGORIES } from './gift-config.js?v=1.7.102';
import { CHARACTERS } from './config.js?v=1.7.102';
const $=id=>document.getElementById(id);
const names=id=>CHARACTERS[id]?.name||id;
const box=open=>`../assets/pet/gifts/gift_box_${open?'open':'closed'}.webp?v=1.7.102`;
const date=at=>new Date(at).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'});
function node(tag,text,cls){const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;}
function button(text,fn){const b=node('button',text);b.type='button';b.onclick=fn;return b;}
function image(src,alt){
  const wrap=node('span'),im=node('img');im.alt=alt;im.src=src;im.width=im.height=112;
  const fallback=node('span','画像を読み込めませんでした。');fallback.hidden=true;
  const retry=button('画像を再読み込み',()=>{im.src=src+'&retry='+Date.now();});retry.hidden=true;
  im.onerror=()=>{im.hidden=true;fallback.hidden=retry.hidden=false;};
  im.onload=()=>{im.hidden=false;fallback.hidden=retry.hidden=true;};wrap.append(im,fallback,retry);return wrap;
}
function stars(g){return node('p','★'.repeat(g.rarity),g.rarity===4?'gift-ur':'gift-stars');}
export function mount({refresh,residents,busy,store}) {
  const dialog=$('gift-dialog'),content=$('gift-content');
  let meta,locked=false,opener,resultId,retryAction,closeRequested=null,resultDisplayed=false,noticeKind=null;
  let dialogSession=0,closing=false;
  function clearError(){for(const id of ['gift-error','gift-dialog-error'])$(id).textContent='';for(const id of ['gift-retry','gift-dialog-retry'])$(id).hidden=true;retryAction=null;}
  function failure(error,fn,options){
    const message=(options.message?.()||'')+error.message;
    for(const id of ['gift-error','gift-dialog-error'])$(id).textContent=message;
    for(const id of ['gift-retry','gift-dialog-retry'])$(id).hidden=false;
    retryAction={fn,options};
  }
  async function run(fn,options={}){
    if(locked)return;locked=true;
    try{const result=await fn();if(!options.background)clearError();return result;}
    catch(e){if(!options.background||!retryAction)failure(e,fn,options);if(options.background)clearAnimations();}
    finally{locked=false;if(closeRequested){const request=closeRequested;closeRequested=null;void run(()=>finishClose(request));}}
  }
  if($('gift-dialog-fail')) $('gift-dialog-fail').onclick=()=>{store.injectFailure(true);$('gift-dialog-fault-status').textContent='開発用：保存失敗中';};
  if($('gift-dialog-recover')) $('gift-dialog-recover').onclick=()=>{store.injectFailure(false);$('gift-dialog-fault-status').textContent='保存を復旧しました。もう一度試してください。';};
  for(const id of ['gift-retry','gift-dialog-retry'])$(id).onclick=()=>{if(retryAction)void run(retryAction.fn,{...retryAction.options,background:false});};
  function update(m){
    if(meta&&meta.epoch!==m.epoch)clearAnimations();
    meta=m;pruneAnimations();
    const chest=$('gift-chest');chest.hidden=m.unopened===0;chest.setAttribute('aria-label',`未開封のプレゼント ${m.unopened}個`);$('gift-chest-count').textContent=m.unopened;
    if(m.offlineNotice){noticeKind='offline';$('gift-notice').textContent=`お留守番中にプレゼントを${m.offlineNotice}個見つけたよ！`;}
    else if(noticeKind==='offline'){noticeKind=null;$('gift-notice').textContent='';}
    $('gift-inbox-count').textContent=m.unopened;
    $('gift-book-count').textContent=`${Object.keys(m.counts).length}／25`;
    $('gift-inbox').setAttribute('aria-label',`プレゼント（${m.unopened}）`);
    $('gift-book').setAttribute('aria-label',`プレゼントずかん（${Object.keys(m.counts).length}／25）`);
  }
  function show(title){resultId=null;resultDisplayed=false;dialog.classList.remove('gift-results');$('gift-title').textContent=title;content.replaceChildren();if(!dialog.open){++dialogSession;opener=document.activeElement;dialog.showModal();}dialog.scrollTop=0; $('gift-title').focus({preventScroll:true});}
  async function finishClose(request){
    // A saved retry belongs to one displayed receipt and one dialog session.
    if(closing||request.session!==dialogSession||!dialog.open)return;
    if(request.allowAck&&request.id!==resultId)return;
    closing=true;
    try{
      // A failed/unfinished display must remain in the durable pending inbox.
      if(request.allowAck&&request.id&&resultDisplayed)await store.acknowledge(request.id);
      if(request.session!==dialogSession)return;
      resultId=null;resultDisplayed=false;dialog.close();const destination=opener?.isConnected&&!opener.closest('[hidden]')?opener:$('gift-inbox');destination?.focus({preventScroll:true});
    }finally{closing=false;}
  }
  async function close(allowAck=true){
    if(closing)return;
    const request={session:dialogSession,id:resultId,allowAck:!!allowAck&&resultDisplayed};
    // Repeated early closes must not become an acknowledgement after rendering.
    if(locked){closeRequested??=request;return;}
    await run(()=>finishClose(request));
  }
  $('gift-close').onclick=()=>void close();dialog.addEventListener('cancel',e=>{e.preventDefault();void close();});
  async function results(result,animate=false,recovered=false){
    if(!result){show('開封状態が更新されました');content.append(node('p','別の画面で開封済みです。'),button('確定済み結果を確認',inbox));return;}
    show(recovered?'前回の開封結果':result.complete?'25種類コンプリート！ おめでとう！':'プレゼントを開けたよ！');resultId=result.id;
    if(recovered){
      content.append(node('p','前回の結果を表示しています。もう獲得しているプレゼントです。'),node('p',`開けた日時：${date(result.at)}`));
      if(result.complete)content.append(node('p','25種類コンプリート！ おめでとう！'));
    }
    if(result.complete){const claim=await store.claimCelebration();if(claim.animate){const cheer=node('p','★ ★ ★ 25種類あつまったよ！ ★ ★ ★','gift-celebrate');content.append(cheer);}}
    const stage=image(box(false),'プレゼント箱');content.append(stage);
    if(animate){stage.classList.add('gift-shake');await new Promise(r=>setTimeout(r,matchMedia('(prefers-reduced-motion: reduce)').matches?0:900));}
    // The durable receipt can always be restored, even if this visual stage is interrupted.
    const opened=image(box(true),'開いたプレゼント箱');opened.classList.add('gift-result-box');stage.replaceWith(opened);
    // Only the committed receipt describes what this operation actually acquired.
    const summary=node('div',null,'gift-result-summary');
    summary.append(node('p',`${result.groups.reduce((n,g)=>n+g.count,0)}個${recovered?'獲得済み':'ゲット！'}`,'gift-result-total'),node('p',`${result.groups.length}種類のプレゼントを${recovered?'獲得済み':'獲得'}`));
    content.prepend(summary);dialog.classList.add('gift-results');dialog.scrollTop=0;
    const grid=node('div',null,'gift-grid');for(const group of result.groups){const g=GIFTS.find(g=>g.id===group.giftId),card=node('section',null,'gift-card');
      const art=node('div',null,'gift-result-art'),badge=node('span',`×${group.count}`,'gift-count-badge');
      badge.setAttribute('role','img');badge.setAttribute('aria-label',`今回 ${group.count}個獲得`);art.append(image(g.image,g.name),badge);
      card.append(art,node('h3',g.name),stars(g));
      if(g.rarity===4)card.append(node('p','UR','gift-ur'));
      if(group.isNew)card.append(node('p','NEW','gift-new'));
      card.append(node('p',`累積所持 ${group.total}個`));grid.append(card);}
    content.append(grid);resultDisplayed=true;
  }
  async function open(ids){
    if(locked)return;
    // This object survives retry: neither the target set nor the receipt is rebuilt.
    const operation={targets:ids?[...ids]:null,receipt:null,saved:false};
    await run(async()=>{
      if(operation.targets===null)operation.targets=(await store.snapshot()).ids;
      if(!operation.saved){
        const r=await store.openGifts(operation.targets);
        operation.receipt=r.result;operation.saved=true;update(r.meta);
      }
      const recovered=!!operation.savedDisplayAttempt;operation.savedDisplayAttempt=true;
      await results(operation.receipt,!recovered,recovered);
    },{message:()=>operation.saved?'開封は保存済みです。確定した結果の表示を復旧します。':'開封を保存できませんでした。もう一度試してください。'});
  }
  async function inbox(){await run(async()=>{
    update((await store.readOfflineNotice()).meta);
    const p=await store.pending();if(p.rows.length){update(p.meta);await results(p.rows[0],false,true);return;}
    const r=await store.inbox();update(r.meta);show('未開封のプレゼント');
    if(!r.rows.length){content.append(node('p','まだプレゼントはありません。'));return;}
    const snapshot=await store.snapshot();content.append(button(`まとめて開ける（${snapshot.ids.length}個）`,()=>open()));
    const grid=node('div',null,'gift-grid');for(const f of r.rows){const c=node('section',null,'gift-card');c.append(node('p',`${names(f.petId)}が発見`),image(box(false),'中身はお楽しみ'),node('p',date(f.at)),button('開ける',()=>open([f.id])));grid.append(c);}content.append(grid);
    if(r.meta.unopened>50)content.append(node('p','先に見つかった箱を50個ずつ表示します。まとめて開けると全件が対象です。'));
  });}
  $('gift-inbox').onclick=inbox;$('gift-chest').onclick=inbox;
  const categories=['お菓子','おもちゃ','家具','本','アクセサリー'];
  function detail(g){const stats=meta.counts[g.id];if(!stats)return;
    show(g.name);const d=node('div',null,'gift-detail');
    d.append(image(g.image,g.name),node('p',categories[CATEGORIES.indexOf(g.category)]),stars(g),node('p',`累積 ${stats.count}個`),node('p',`初回発見：${date(stats.firstAt)}・${names(stats.firstPet)}`));
    for(const [id,count] of Object.entries(stats.pets))d.append(node('p',`${names(id)}：${count}回`));
    content.append(d,button('ずかんに戻る',book));
  }
  async function book(){await run(async()=>{update((await store.load()).meta);show('プレゼントずかん');
    const n=Object.keys(meta.counts).length;content.append(node('p',`${n}／25種類${meta.complete?'・コンプリート！':''}`));
    const progress=node('progress');progress.max=25;progress.value=n;progress.setAttribute('aria-label','全体の収集数');content.append(progress);
    for(const [i,category] of CATEGORIES.entries()){
      const gifts=GIFTS.filter(g=>g.category===category).sort((a,b)=>a.rarity-b.rarity);
      content.append(node('h3',`${categories[i]} ${gifts.filter(g=>meta.counts[g.id]).length}／5`));const grid=node('div',null,'gift-grid');
      for(const g of gifts){const stats=meta.counts[g.id],card=node('section',null,'gift-card');
        if(stats)card.append(image(g.image,g.name),button(g.name,()=>detail(g)),stars(g),node('p',`${stats.count}個`));
        else {card.append(node('p','未獲得'),stars(g));if(g.exclusive)card.append(node('p',`${names(g.exclusive)}限定`));}
        grid.append(card);
      }content.append(grid);
    }
  });}
  $('gift-book').onclick=book;
  // One pump, one active marker per resident. No per-find detached timers.
  const animations=new Map();let animationTimer=null;
  const resetChannel=typeof BroadcastChannel==='function'?new BroadcastChannel('pet-gifts-trial-animations'):null;
  if(resetChannel)resetChannel.onmessage=()=>clearAnimations();
  function removeAnimation(id){const q=animations.get(id);q?.active?.marker.remove();animations.delete(id);}
  function clearAnimations(){
    for(const id of animations.keys())removeAnimation(id);
    if(animationTimer!==null)clearInterval(animationTimer);animationTimer=null;
    if(noticeKind==='active'){noticeKind=null;$('gift-notice').textContent='';}
  }
  function pruneAnimations(){for(const [id,q] of animations){
    if(!meta?.care.pets[id]||residents.get(id)!==q.entity)removeAnimation(id);
  }}
  function placeMarker(marker,e){const r=e.pet.getBoundingClientRect(),room=$('room').getBoundingClientRect();marker.style.left=`${Math.max(0,Math.min(room.width-64,r.left-room.left+r.width/2))}px`;marker.style.top=`${Math.max(0,r.top-room.top)}px`;}
  function pump(){
    if(!enabled||document.hidden){clearAnimations();return;}
    pruneAnimations();
    for(const [id,q] of animations){
      const e=q.entity;
      if(q.active){
        if(Date.now()>=q.active.until){q.active.marker.remove();q.active=null;}
        else{placeMarker(q.active.marker,e);continue;}
      }
      if(!q.pending.length){removeAnimation(id);continue;}
      if(busy()||!e.images||!['idle','walk','sit','sleep','blink','depth'].includes(e.model.state))continue;
      q.pending.shift();e.model.enter('happy');
      const marker=node('span',null,'gift-marker');marker.append(node('span','！','gift-exclamation'));marker.setAttribute('aria-hidden','true');marker.dataset.petId=id;marker.append(image(box(false),''));$('room').append(marker);placeMarker(marker,e);
      q.active={marker,until:Date.now()+(matchMedia('(prefers-reduced-motion: reduce)').matches?700:1800)};
    }
    if(!animations.size&&animationTimer!==null){clearInterval(animationTimer);animationTimer=null;}
  }
  function announce(added){
    if(!enabled||document.hidden)return;
    for(const f of added||[]){
      const e=residents.get(f.petId);if(!e||!meta?.care.pets[f.petId])continue;
      noticeKind='active';$('gift-notice').textContent=`${names(f.petId)}がプレゼントを見つけたよ！`;
      let q=animations.get(f.petId);if(!q){q={entity:e,pending:[],active:null};animations.set(f.petId,q);}
      q.pending.push(f.id);
    }
    if(animations.size&&animationTimer===null)animationTimer=setInterval(pump,100);
  }
  if($('gift-tools')) {
  const tools=$('gift-tools');const pet=node('select');pet.setAttribute('aria-label','発見者');for(const id of Object.keys(CHARACTERS))pet.add(new Option(names(id),id));
  const gift=node('select');gift.setAttribute('aria-label','指定アイテム');for(const g of GIFTS)gift.add(new Option(`${g.name} ${'★'.repeat(g.rarity)}`,g.id));
  tools.append(pet,gift,button('指定したプレゼントを強制発見',()=>run(async()=>{const r=await store.force(pet.value,[gift.value]);update(r.meta);await announce(r.added);})),button('同じ箱を5個生成（重複確認）',()=>run(async()=>{const r=await store.force(pet.value,Array(5).fill(gift.value));update(r.meta);announce(r.added);})),button('保存失敗を有効にする',()=>{store.injectFailure(true);$('gift-notice').textContent='開発用：保存失敗中';}),button('保存を復旧する',()=>{store.injectFailure(false);$('gift-notice').textContent='開発用：保存を復旧しました。再試行できます。';}),button('プレゼント試作データを初期化',()=>{if(confirm('このプレゼント試作の育成・コイン・全プレゼントを初期化しますか？'))run(async()=>{clearAnimations();update((await store.reset()).meta);resetChannel?.postMessage('reset');resultId=null;resultDisplayed=false;if(dialog.open)dialog.close();await refresh();});}));
  $('care-reset').hidden=true;
  const count=node('select');count.setAttribute('aria-label','所有ペット数');for(const n of [0,1,2,3])count.add(new Option(`${n}匹`,n));count.value=3;
  const level=node('input');level.type='number';level.min=1;level.max=10;level.value=1;level.setAttribute('aria-label','ペットのレベル');
  const minutes=node('input');minutes.type='number';minutes.min=0;minutes.max=10080;minutes.value=60;minutes.setAttribute('aria-label','経過分');
  const mode=node('select');mode.setAttribute('aria-label','時間判定モード');mode.add(new Option('起動中','active'));mode.add(new Option('非起動中','inactive'));
  tools.prepend(count,level,button('所有数・レベルを設定',()=>run(async()=>{update((await store.configure(+count.value,+level.value)).meta);await refresh();})));
  tools.append(minutes,mode,button('指定した分だけ時間を進める',()=>run(async()=>{const r=await store.simulate(+minutes.value,mode.value);update(r.meta);report(r.added);await refresh();})),
    button('次のJST日付へ進める',()=>run(async()=>{const r=await store.load();const next=(Math.floor((r.meta.high+9*3600000)/86400000)+1)*86400000-9*3600000;const n=await store.simulate((next-r.meta.high)/60000,'inactive');update(n.meta);report(n.added);})),
    button('図鑑残り1種類（3匹が必要）',()=>fixture(false)),button('全25種類を生成（3匹が必要）',()=>fixture(true)));
  async function fixture(complete){if(!confirm('プレゼント履歴だけを確認用の状態に置き換えますか？'))return;await run(async()=>{await store.collectionFixture(complete);const r=await store.openGifts((await store.snapshot()).ids);update(r.meta);await results(r.result);});}
  }
  function report(added){const offline=added?.filter(f=>f.mode==='inactive').length||0;if(offline){noticeKind='offline';$('gift-notice').textContent=`お留守番中にプレゼントを${offline}個見つけたよ！`;}void announce(added?.filter(f=>f.mode!=='inactive'));}
  window.addEventListener('gift-saved',e=>{update(e.detail.meta);report(e.detail.added);});
  let enabled=true;
  async function heartbeat(){if(!enabled)return;try{const r=await store.heartbeat(!document.hidden);update(r.meta);report(r.added);}catch(e){if(!retryAction)failure(e,heartbeat,{});clearAnimations();}}
  document.addEventListener('visibilitychange',()=>{if(document.hidden)clearAnimations();void heartbeat();});
  window.addEventListener('pagehide',()=>{enabled=false;clearAnimations();void store.heartbeat(false).catch(()=>{});});
  window.addEventListener('pageshow',()=>{clearAnimations();enabled=true;void heartbeat();});
  void heartbeat();setInterval(()=>{if(!document.hidden)void heartbeat();},5000);
}
