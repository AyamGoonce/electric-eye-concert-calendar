/* Offline candidate registry. No HTTP, no publication, no artist mutation. */
'use strict';
const {makeMatcher}=require('./bridge');
const MAX_RECORDS=50000;
function normalizedThread(item) {
  if (!item || typeof item.title!=='string' || typeof item.url!=='string') return null;
  let u; try {u=new URL(item.url);} catch (_) {return null;}
  if (!['http:','https:'].includes(u.protocol) || u.hostname!=='electriceye.freeforums.net' ||
      u.username || u.password || u.port) return null;
  const match=/^\/thread\/([1-9][0-9]{0,15})(?:\/[a-z0-9-]+)?\/?$/i.exec(u.pathname);
  const title=item.title.trim();
  if (!match || !title || title.length>500 || /[\x00-\x1f\x7f]/.test(title)) return null;
  return {threadId:match[1],title,url:'https://electriceye.freeforums.net'+u.pathname};
}
function reconcile(index, incoming, prior={schemaVersion:1,records:[]}, options={}) {
  if (!prior || prior.schemaVersion!==1 || !Array.isArray(prior.records) ||
      !Array.isArray(incoming) || prior.records.length>MAX_RECORDS || incoming.length>MAX_RECORDS) throw Error('Invalid registry input');
  const matcher=makeMatcher(index);
  const records=new Map();
  const tombstones=new Set();
  for (const id of prior.removedThreadIds||[]) {
    if (typeof id!=='string' || !/^[1-9][0-9]{0,15}$/.test(id)) throw Error('Invalid tombstone');
    tombstones.add(id);
  }
  for (const id of options.removedThreadIds||[]) {
    if (typeof id!=='string'|| !/^[1-9][0-9]{0,15}$/.test(id)) throw Error('Invalid removal');
    tombstones.add(id);
  }
  if (tombstones.size>MAX_RECORDS) throw Error('Tombstone size limit exceeded');
  for (const item of prior.records) {
    const n=normalizedThread(item);
    if (!n || n.threadId!==item.threadId || records.has(n.threadId)) throw Error('Invalid previous registry row');
    if (!tombstones.has(n.threadId)) records.set(n.threadId,n);
  }
  // Diffing is by stable thread ID, not mutable slug or reply GUID.
  const snapshot=new Map();
  for (const item of incoming) {
    const n=normalizedThread(item);
    if (!n || tombstones.has(n.threadId)) continue;
    const existing=snapshot.get(n.threadId);
    if (existing && (existing.title!==n.title || existing.url!==n.url)) throw Error('Conflicting snapshot rows: '+n.threadId);
    snapshot.set(n.threadId,n);
  }
  for (const [id,row] of snapshot) records.set(id,row);
  if (records.size>MAX_RECORDS) throw Error('Registry size limit exceeded');
  const output=[...records.values()].sort((a,b)=>a.threadId.localeCompare(b.threadId,'en',{numeric:true})).map(row=>({
    ...row, artistSlugs:[...new Set(matcher.matchThreadTitle(row.title).map(x=>x.slug))].sort(),
    // RSS does not prove which board a thread belongs to or that it remains public.
    status:'candidate-board-unverified'
  }));
  return {schemaVersion:1,stage:'offline-candidates-only',records:output,removedThreadIds:[...tombstones].sort()};
}
module.exports={normalizedThread,reconcile};
