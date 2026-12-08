import * as store from './gift-storage.js?v=1.7.84';
import { GIFTS, CATEGORIES } from './gift-config.js?v=1.7.84';
import { CHARACTERS } from './config.js?v=1.7.84';
const $=id=>document.getElementById(id);
const names=id=>CHARACTERS[id]?.name||id;
const box=open=>`../assets/pet/gifts/gift_box_${open?'open':'closed'}.webp?v=1.7.84`;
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
export function mount({refresh,residents,busy}) {
  const dialog=$('gift-dialog'),content=$('gift-content');let meta,locked=false,opener,resultId,retryAction,closeRequested=false;
  async function run(fn){if(locked)return;locked=true;try{$('gift-error').textContent='';$('gift-retry').hidden=true;return await fn();}
    catch(e){$('gift-error').textContent=e.message;retryAction=fn;$('gift-retry').hidden=false;}finally{locked=false;if(closeRequested){closeRequested=false;void close();}}}
  $('gift-retry').onclick=()=>run(retryAction);
  function update(m){meta=m;if(m.offlineNotice)$('gift-notice').textContent=`お留守番中にプレゼントを${m.offlineNotice}個見つけたよ！`;$('gift-inbox').textContent=`プレゼント（${m.unopened}）`;$('gift-book').textContent=`プレゼントずかん（${Object.keys(m.counts).length}／25）`;}
  function show(title){$('gift-title').textContent=title;content.replaceChildren();if(!dialog.open){opener=document.activeElement;dialog.showModal();} $('gift-title').focus({preventScroll:true}); }
  let closing=false;
  async function close(){if(locked){closeRequested=true;return;}if(closing)return;closing=true;try{if(resultId)await store.acknowledge(resultId);resultId=null;dialog.close();opener?.focus({preventScroll:true});}catch(e){$('gift-error').textContent=e.message;retryAction=close;$('gift-retry').hidden=false;}finally{closing=false;}}
  $('gift-close').onclick=close;dialog.addEventListener('cancel',e=>{e.preventDefault();void close();});
  async function results(result,animate=false){
    if(!result){show('開封状態が更新されました');content.append(node('p','別の画面で開封済みです。'),button('確定済み結果を確認',inbox));return;}resultId=result.id;show(result.complete?'25種類コンプリート！ おめでとう！':'プレゼントを開けたよ！');
    if(result.complete){const claim=await store.claimCelebration();if(claim.animate){const cheer=node('p','★ ★ ★ 25種類あつまったよ！ ★ ★ ★','gift-celebrate');content.append(cheer);}}
    const stage=image(box(false),'プレゼント箱');content.append(stage);
    if(animate){stage.classList.add('gift-shake');await new Promise(r=>setTimeout(r,matchMedia('(prefers-reduced-motion: reduce)').matches?0:900));}
    // The durable receipt can always be restored, even if this visual stage is interrupted.
    stage.replaceWith(image(box(true),'開いたプレゼント箱'));
    const grid=node('div',null,'gift-grid');for(const group of result.groups){const g=GIFTS.find(g=>g.id===group.giftId),card=node('section',null,'gift-card');
      card.append(image(g.image,g.name),node('h3',g.name),stars(g),node('p',group.isNew?'NEW':`累積 ${group.total}個`,group.isNew?'gift-new':''),node('p',`今回 ${group.count}個・所持 ${group.total}個`));grid.append(card);}
    content.append(grid);
  }
  async function open(ids){await run(async()=>{const targets=ids??(await store.snapshot()).ids;const r=await store.openGifts(targets);update(r.meta);await results(r.result,true);});}
  async function inbox(){await run(async()=>{
    await store.readOfflineNotice();
    const p=await store.pending();if(p.rows.length){update(p.meta);await results(p.rows[0]);return;}
    const r=await store.inbox();update(r.meta);show('未開封のプレゼント');
    if(!r.rows.length){content.append(node('p','まだプレゼントはありません。'));return;}
    const snapshot=await store.snapshot();content.append(button(`まとめて開ける（${snapshot.ids.length}個）`,()=>open()));
    const grid=node('div',null,'gift-grid');for(const f of r.rows){const c=node('section',null,'gift-card');c.append(node('p',`${names(f.petId)}が発見`),image(box(false),'中身はお楽しみ'),node('p',date(f.at)),button('開ける',()=>open([f.id])));grid.append(c);}content.append(grid);
    if(r.meta.unopened>50)content.append(node('p','先に見つかった箱を50個ずつ表示します。まとめて開けると全件が対象です。'));
  });}
  $('gift-inbox').onclick=inbox;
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
        else card.append(node('p','？ 未獲得'),stars(g),node('p',g.exclusive?`${names(g.exclusive)}限定`:'みんなが見つけられるよ'));
        grid.append(card);
      }content.append(grid);
    }
  });}
  $('gift-book').onclick=book;
  async function announce(added){for(const f of added||[]){$('gift-notice').textContent=`${names(f.petId)}がプレゼントを見つけたよ！`;const e=residents.get(f.petId);if(!e)continue;
      const deadline=Date.now()+30000;const timer=setInterval(()=>{if(Date.now()>deadline||document.hidden){clearInterval(timer);return;}
        if(busy()||!e.images||!['idle','walk','sit','sleep','blink','depth'].includes(e.model.state))return;
        clearInterval(timer);e.model.enter('happy');const marker=node('span','！','gift-marker');marker.append(image(box(false),''));$('room').append(marker);
        const position=setInterval(()=>{const r=e.pet.getBoundingClientRect(),room=$('room').getBoundingClientRect();marker.style.left=`${Math.max(0,Math.min(room.width-64,r.left-room.left+r.width/2))}px`;marker.style.top=`${Math.max(0,r.top-room.top)}px`;},50);
        setTimeout(()=>{clearInterval(position);marker.remove();},matchMedia('(prefers-reduced-motion: reduce)').matches?700:1800);
      },100);
    }}
  const tools=$('gift-tools');const pet=node('select');pet.setAttribute('aria-label','発見者');for(const id of Object.keys(CHARACTERS))pet.add(new Option(names(id),id));
  const gift=node('select');gift.setAttribute('aria-label','指定アイテム');for(const g of GIFTS)gift.add(new Option(`${g.name} ${'★'.repeat(g.rarity)}`,g.id));
  tools.append(pet,gift,button('指定したプレゼントを強制発見',()=>run(async()=>{const r=await store.force(pet.value,[gift.value]);update(r.meta);await announce(r.added);})),button('同じ箱を5個生成（重複確認）',()=>run(async()=>{update((await store.force(pet.value,Array(5).fill(gift.value))).meta);})),button('保存失敗を有効にする',()=>{store.injectFailure(true);$('gift-notice').textContent='開発用：保存失敗中';}),button('保存を復旧する',()=>{store.injectFailure(false);$('gift-notice').textContent='開発用：保存を復旧しました。再試行できます。';}),button('プレゼント試作データを初期化',()=>{if(confirm('このプレゼント試作の育成・コイン・全プレゼントを初期化しますか？'))run(async()=>{update((await store.reset()).meta);resultId=null;if(dialog.open)dialog.close();await refresh();});}));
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
  function report(added){const offline=added?.filter(f=>f.mode==='inactive').length||0;if(offline)$('gift-notice').textContent=`お留守番中にプレゼントを${offline}個見つけたよ！`;void announce(added?.filter(f=>f.mode!=='inactive'));}
  window.addEventListener('gift-saved',e=>{update(e.detail.meta);report(e.detail.added);});
  let enabled=true;
  async function heartbeat(){if(!enabled)return;await run(async()=>{const r=await store.heartbeat(!document.hidden);update(r.meta);report(r.added);});}
  document.addEventListener('visibilitychange',()=>{void heartbeat();});
  window.addEventListener('pagehide',()=>{enabled=false;void store.heartbeat(false).catch(()=>{});});
  window.addEventListener('pageshow',()=>{enabled=true;void heartbeat();});
  void heartbeat();setInterval(()=>{if(!document.hidden)void heartbeat();},5000);
}
