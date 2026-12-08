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
  const dialog=$('gift-dialog'),content=$('gift-content');let meta,locked=false,opener,resultId,retryAction;
  async function run(fn){if(locked)return;locked=true;try{$('gift-error').textContent='';$('gift-retry').hidden=true;return await fn();}
    catch(e){$('gift-error').textContent=e.message;retryAction=fn;$('gift-retry').hidden=false;}finally{locked=false;}}
  $('gift-retry').onclick=()=>run(retryAction);
  function update(m){meta=m;$('gift-inbox').textContent=`プレゼント（${m.unopened}）`;$('gift-book').textContent=`プレゼントずかん（${Object.keys(m.counts).length}／25）`;}
  function show(title){$('gift-title').textContent=title;content.replaceChildren();if(!dialog.open){opener=document.activeElement;dialog.showModal();} }
  async function close(){await run(async()=>{if(resultId)await store.acknowledge(resultId);resultId=null;dialog.close();opener?.focus({preventScroll:true});});}
  $('gift-close').onclick=close;dialog.addEventListener('cancel',e=>{e.preventDefault();void close();});
  async function results(result,animate=false){
    if(!result)return inbox();resultId=result.id;show(result.complete?'25種類コンプリート！ おめでとう！':'プレゼントを開けたよ！');
    const stage=image(box(false),'プレゼント箱');content.append(stage);
    if(animate){stage.classList.add('gift-shake');await new Promise(r=>setTimeout(r,matchMedia('(prefers-reduced-motion: reduce)').matches?0:900));}
    // The durable receipt can always be restored, even if this visual stage is interrupted.
    stage.replaceWith(image(box(true),'開いたプレゼント箱'));
    const grid=node('div',null,'gift-grid');for(const group of result.groups){const g=GIFTS.find(g=>g.id===group.giftId),card=node('section',null,'gift-card');
      card.append(image(g.image,g.name),node('h3',g.name),stars(g),node('p',group.isNew?'NEW':`累積 ${group.total}個`,group.isNew?'gift-new':''),node('p',`今回 ${group.count}個・所持 ${group.total}個`));grid.append(card);}
    content.append(grid);
  }
  async function open(ids){await run(async()=>{const r=await store.openGifts(ids);update(r.meta);await results(r.result,true);});}
  async function inbox(){await run(async()=>{
    const p=await store.pending();if(p.rows.length){update(p.meta);await results(p.rows[0]);return;}
    const r=await store.inbox();update(r.meta);show('未開封のプレゼント');
    if(!r.rows.length){content.append(node('p','まだプレゼントはありません。'));return;}
    const snapshot=await store.snapshot();content.append(button(`まとめて開ける（${snapshot.ids.length}個）`,()=>open(snapshot.ids)));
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
  run(async()=>{update((await store.load()).meta);});
  // Receipts are offered through the inbox; no forced modal on arrival.
  setInterval(()=>{if(!locked)run(async()=>{const r=await store.load();update(r.meta);});},5000);
}
