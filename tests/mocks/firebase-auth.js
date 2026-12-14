// 測試用的假 Firebase Auth：一般成員密碼固定是 "staffpw"；Google 登入一律成功（是否為管理員由 window.__isAdmin 決定）。
// window.__preset="google" 可模擬「重新打開時已經是 Google 登入狀態」。
let cb=null, cur=(window.__preset==='google')?{displayName:'x',providerData:[{providerId:'google.com'}]}:null;
export const getAuth=()=>({});
export class GoogleAuthProvider{}
export async function signInWithPopup(){ cur={displayName:window.__gname,providerData:[{providerId:'google.com'}]}; window.__signedIn=true; cb&&cb(cur); return {user:cur}; }
export async function signInWithEmailAndPassword(a,email,pwd){ if(pwd!=='staffpw') throw {code:'auth/invalid-credential'}; cur={providerData:[{providerId:'password'}]}; cb&&cb(cur); return {user:cur}; }
export async function signOut(){ cur=null; window.__signedIn=false; cb&&cb(null); }
export function onAuthStateChanged(a,f){ cb=f; setTimeout(()=>f(cur),0); }
