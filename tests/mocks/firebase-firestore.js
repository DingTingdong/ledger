// 測試用的假 Firestore：資料存在瀏覽器 localStorage["__mockdb"]，只實作 index.html 用到的功能。
// window.__isAdmin=true 時 admin_probe 讀取成功（模擬管理員）；window.__hang=true 時寫入永不完成（模擬離線）。
const KEY="__mockdb";
const load=()=>JSON.parse(localStorage.getItem(KEY)||'{}');
const save=d=>localStorage.setItem(KEY,JSON.stringify(d));
const listeners=new Set(); const notify=()=>listeners.forEach(f=>f());
window.__reads=0;
export const getFirestore=()=>({});
export const collection=(db,name)=>({col:name,conds:[]});
export const doc=(db,col,id)=>({col,id});
export const where=(field,op,val)=>({field,op,val});
export const orderBy=()=>null; export const limit=()=>null;
export const query=(c,...cs)=>({col:c.col,conds:[...(c.conds||[]),...cs.filter(x=>x&&x.field)]});
const ok=(v,c)=>{const x=v[c.field];return c.op==='=='?x===c.val:c.op==='>='?x>=c.val:c.op==='<='?x<=c.val:c.op==='<'?x<c.val:true;};
const snapDocs=q=>{const d=load()[q.col]||{};const out=Object.keys(d).filter(id=>(q.conds||[]).every(c=>ok(d[id],c))).map(id=>({id,ref:{col:q.col,id},data:()=>d[id]}));window.__reads+=out.length;return out;};
export async function getDocs(q){const docs=snapDocs(q);return {docs,empty:!docs.length,size:docs.length};}
export async function getDoc(r){ if(r.col==='admin_probe'){ if(window.__isAdmin) return {exists:()=>false}; throw {code:'permission-denied'}; } const v=(load()[r.col]||{})[r.id]; return {exists:()=>!!v,data:()=>v?JSON.parse(JSON.stringify(v)):undefined}; }
export const getDocFromServer = getDoc;
export const getDocsFromServer = getDocs;
let pendingBackupDate = false;
const isConfig = ref => ref.col === "settings" && ref.id === "config";
export function setDoc(ref, data, options) {
  const dbData = load();
  const documents = dbData[ref.col] ??= {};
  const base = (options?.merge || options?.mergeFields) ? documents[ref.id] || {} : {};
  const next = { ...base };
  for (const [key, value] of Object.entries(data)) {
    next[key] = value?.__au ? [...(base[key] || []), ...value.__au] : value;
  }
  documents[ref.id] = next;
  save(dbData);
  if (isConfig(ref) && "lastBackupAt" in data && window.__delayBackupDate) {
    pendingBackupDate = true;
    notify();
    return new Promise((resolve, reject) => {
      window.__settleBackupDate = accepted => {
        pendingBackupDate = false;
        if (!accepted) {
          const current = load();
          const config = current.settings.config;
          if ("lastBackupAt" in base) config.lastBackupAt = base.lastBackupAt;
          else delete config.lastBackupAt;
          save(current);
        }
        notify();
        if (accepted) resolve();
        else reject({ code: "permission-denied" });
      };
    });
  }
  notify();
  return window.__hang ? new Promise(() => {}) : Promise.resolve();
}
export const arrayUnion=(...x)=>({__au:x});
export async function updateDoc(r,p){const d=load();const o=d[r.col][r.id];for(const[k,v]of Object.entries(p)){if(v&&v.__au){o[k]=[...(o[k]||[]),...v.__au];}else o[k]=v;}save(d);notify();}
export async function deleteDoc(r){const d=load();delete d[r.col][r.id];save(d);notify();}
export function writeBatch(){const ops=[];return {delete(r){ops.push(r);},async commit(){const d=load();ops.forEach(r=>{delete (d[r.col]||{})[r.id];});save(d);notify();}};}
export async function runTransaction(db, fn) {
  const pending = [];
  const transaction = {
    get: async ref => ({ id: ref.id, ...await getDoc(ref) }),
    set: (ref, data) => { pending.push({ ref, data }); },
    update: (ref, data) => { pending.push({ ref, data, update: true }); }
  };
  const result = await fn(transaction);
  if (pending.length) {
    const dbData = load();
    for (const { ref, data, update } of pending) {
      const documents = dbData[ref.col] ??= {};
      const existing = documents[ref.id];
      if (update && !existing) throw { code: "not-found" };
      if (!update && existing) return false;
      documents[ref.id] = update ? { ...existing, ...data } : data;
    }
    save(dbData);
    notify();
  }
  return result;
}
export function onSnapshot(q,opts,cb){if(typeof opts==='function')cb=opts;if(q.id){const f=()=>setTimeout(()=>{const v=(load()[q.col]||{})[q.id];cb({exists:()=>!!v,data:()=>v,metadata:{fromCache:false,hasPendingWrites:isConfig(q) && pendingBackupDate}});},0);listeners.add(f);f();return()=>listeners.delete(f);}const f=()=>setTimeout(()=>cb({docs:snapDocs(q),metadata:{fromCache:false,hasPendingWrites:false}}),0);listeners.add(f);f();return()=>listeners.delete(f);}
export const initializeFirestore=()=>({}); export const persistentLocalCache=()=>({}); export const persistentMultipleTabManager=()=>({});
export async function terminate(){} export async function clearIndexedDbPersistence(){ window.__cacheCleared=true; }
