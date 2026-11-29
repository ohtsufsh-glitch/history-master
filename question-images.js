"use strict";
// 問題画像の保管は1問のimageだけに限定。外部URLやSVGを解釈しない。
const MAX_QUESTION_IMAGE_BYTES=128*1024;
const MAX_QUESTION_IMAGE_DATA_CHARS=20*1024*1024;
function validateQuestionImage(image){
  if(!image||typeof image!=="object"||Array.isArray(image)||Object.keys(image).some(k=>!["src","alt","caption"].includes(k)))throw new Error("imageはsrc・alt・captionを持つオブジェクトにしてください。");
  const {src,alt,caption}=image;
  if(typeof alt!=="string"||!alt.trim()||alt.length>250)throw new Error("画像altは1〜250文字で指定してください。");
  if(caption!==undefined&&(typeof caption!=="string"||!caption.trim()||caption.length>500))throw new Error("画像captionは1〜500文字または省略してください。");
  if(typeof src!=="string"||src.length>MAX_QUESTION_IMAGE_BYTES*4/3+128)throw new Error("画像は128KiB以下のPNG/JPEG/WebPにしてください。");
  const m=/^data:image\/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})$/.exec(src);
  if(!m)throw new Error("画像srcはPNG/JPEG/WebPのbase64 data URIだけに対応します。");
  let raw;try{raw=atob(m[2]);}catch{throw new Error("画像base64が不正です。");}
  if(raw.length<16||raw.length>MAX_QUESTION_IMAGE_BYTES)throw new Error("画像バイナリは128KiB以下にしてください。");
  const b=i=>raw.charCodeAt(i);
  const png=m[1]==="png"&&b(0)===137&&raw.slice(1,4)==="PNG"&&b(4)===13&&b(5)===10&&b(6)===26&&b(7)===10;
  const jpeg=m[1]==="jpeg"&&b(0)===255&&b(1)===216&&b(2)===255;
  const webp=m[1]==="webp"&&raw.slice(0,4)==="RIFF"&&raw.slice(8,12)==="WEBP";
  if(!png&&!jpeg&&!webp)throw new Error("画像の内容と形式が一致しません。");
  return {src,alt:alt.trim(),...(caption===undefined?{}:{caption:caption.trim()})};
}
function assertQuestionImageBudget(questions){
  let total=0;
  for(const q of questions)if(q.image!==undefined){
    validateQuestionImage(q.image);total+=q.image.src.length;
    if(total>MAX_QUESTION_IMAGE_DATA_CHARS)throw new Error("保存する画像データ合計が20MiBを超えます。画像を圧縮してください。");
  }
}
function duplicateQuestionKey(q){return contentKey(q)+"|image:"+(q.image?.src||"");}
let questionImageToken=0;
function renderQuestionImage(q){
  const area=$("question-image-area"),open=$("question-image-open"),img=$("question-image"),cap=$("question-image-caption"),error=$("question-image-error");
  if($("question-image-dialog").open)$("question-image-dialog").close();
  const token=++questionImageToken;img.onload=null;img.onerror=null;
  if(!q.image){open.disabled=true;img.removeAttribute("src");area.classList.add("hidden");return;}
  let v;try{v=validateQuestionImage(q.image);}catch{
    area.classList.remove("hidden");open.classList.add("hidden");open.disabled=true;
    error.textContent="画像を表示できません。選択肢は引き続き操作できます。";error.hidden=false;cap.hidden=true;img.removeAttribute("src");return;
  }
  area.classList.remove("hidden");open.classList.remove("hidden");open.disabled=false;error.hidden=true;error.textContent="";
  cap.hidden=!v.caption;cap.textContent=v.caption||"";open.setAttribute("aria-label","問題画像を拡大表示する："+v.alt);img.alt=v.alt;
  img.onerror=()=>{if(token!==questionImageToken)return;open.classList.add("hidden");open.disabled=true;error.textContent="画像を読み込めませんでした。選択肢は操作できます。";error.hidden=false;};
  img.src=v.src;
}
function openQuestionImage(){
  if(!currentQuestion?.image||$("question-image-open").disabled)return;
  const d=$("question-image-dialog"),img=$("question-image-large"),v=currentQuestion.image,cap=$("question-image-large-caption"),e=$("question-image-large-error");
  e.hidden=true;cap.hidden=!v.caption;cap.textContent=v.caption||"";img.alt=v.alt;img.onerror=()=>{img.classList.add("hidden");e.hidden=false;};
  img.classList.remove("hidden");img.src=v.src;d.showModal();$("question-image-close").focus({preventScroll:true});
}
