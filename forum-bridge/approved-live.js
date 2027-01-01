/* Approved RSS + guest public board metadata pipeline: pure planning/projection.
   No network here; all inputs are validated before use. */
'use strict';
const fs=require('node:fs');
const {makeMatcher}=require('./bridge');
const {normalizedThread}=require('./registry');
const DAY=86400000, MAX=4;
// A verified latest-post timestamp can be supplied by an authorized source.
// Never substitute the time of our metadata check for actual forum activity.
function valid(row) {
  const n=normalizedThread(row);
  if(!n || n.threadId!==row.threadId || row.status!=='public-board-verified' ||
     ![4,11].includes(row.boardId) || !Number.isFinite(Date.parse(row.verifiedAt)))return null;
  const activity=typeof row.lastActivityAt==='string'?Date.parse(row.lastActivityAt):NaN;
  return {...n,boardId:row.boardId,verifiedAt:row.verifiedAt,status:row.status,
    ...(Number.isFinite(activity)&&activity>0&&activity<=Date.parse(row.verifiedAt)?{lastActivityAt:new Date(activity).toISOString()}:{})};
}
function byActivity(a,b){
  return (Date.parse(b.lastActivityAt)||-1)-(Date.parse(a.lastActivityAt)||-1) ||
    b.threadId.length-a.threadId.length || b.threadId.localeCompare(a.threadId);
}
function plan(index, feed, prev, now=Date.now()) {
  const matcher=makeMatcher(index);
  const old=new Map(), incoming=new Map(), negative=new Map();
  if (!Array.isArray(feed)||feed.length>100||!prev||prev.schemaVersion!==1||!Array.isArray(prev.rows)||prev.rows.length>50000) throw Error('Invalid inputs');
  for(const row of prev.negative||[]){
    if(!row||typeof row.threadId!=='string'|| !/^[1-9][0-9]{0,15}$/.test(row.threadId) || !Number.isFinite(Date.parse(row.checkedAt)))throw Error('Invalid negative verification');
    if(now-Date.parse(row.checkedAt)>=0&&now-Date.parse(row.checkedAt)<DAY)negative.set(row.threadId,row.checkedAt);
  }
  for(const row of prev.rows){const n=valid(row);if(!n||old.has(n.threadId))throw Error('Invalid previous row');old.set(n.threadId,n);}
  for(const item of feed){const n=normalizedThread(item);if(!n)continue;const found=incoming.get(n.threadId);if(found&&(found.title!==n.title||found.url!==n.url))throw Error('Conflicting RSS thread');incoming.set(n.threadId,n);}
  const matches=n=>[...new Set(matcher.matchThreadTitle(n.title).map(x=>x.slug))];
  const keep=[],refresh=[],fresh=[];
  for(const [id,n] of old){
    const changed=incoming.get(id);
    if(changed&&(changed.title!==n.title||changed.url!==n.url)){if(matches(changed).length)fresh.push(changed);incoming.delete(id);continue;}
    incoming.delete(id);
    if(!matches(n).length)continue;
    const age=now-Date.parse(n.verifiedAt);
    if(age>=0&&age<=7*DAY)keep.push(n);
    if(age>=5*DAY)refresh.push(n);
  }
  for(const n of incoming.values())if(matches(n).length&&!negative.has(n.threadId))fresh.push(n);
  refresh.sort((a,b)=>Date.parse(a.verifiedAt)-Date.parse(b.verifiedAt));
  // Reserve two slots for new discussions to avoid starving new activity.
  const queue=[...refresh.slice(0,2),...fresh.slice(0,MAX-refresh.slice(0,2).length)];
  if(queue.length<MAX)queue.push(...refresh.slice(2,2+MAX-queue.length));
  return {schemaVersion:1,keep,negative:[...negative].map(([threadId,checkedAt])=>({threadId,checkedAt})),queue:queue.map(({threadId,title,url})=>({threadId,title,url}))};
}
function finalize(index, planned, results, now=Date.now()){
  const matcher=makeMatcher(index), map=new Map(), negative=new Map((planned.negative||[]).map(r=>[r.threadId,r.checkedAt])), requested=new Map(planned.queue.map(r=>[r.threadId,r]));
  if(!Array.isArray(results)||results.length!==requested.size)throw Error('Incomplete verification');
  for(const row of planned.keep){const n=valid(row);if(!n)throw Error('Invalid retained row');map.set(n.threadId,n);}
  const seen=new Set();
  for(const result of results){
    const expected=requested.get(result.threadId);
    if(!expected||seen.has(result.threadId))throw Error('Unexpected verification');
    seen.add(result.threadId);
    const prior=map.get(result.threadId);
    map.delete(result.threadId);
    if(result.status==='not-public-music'){negative.set(result.threadId,new Date(now).toISOString());continue;}
    negative.delete(result.threadId);
    const n=valid(result);
    if(!n||n.title!==expected.title||n.url!==expected.url)throw Error('Mismatched verification');
    if(prior && prior.lastActivityAt && (!n.lastActivityAt || Date.parse(prior.lastActivityAt)>Date.parse(n.lastActivityAt)))
      n.lastActivityAt=prior.lastActivityAt;
    map.set(n.threadId,n);
  }
  const artists=Object.create(null), rows=[];
  for(const n of [...map.values()].sort((a,b)=>a.threadId.localeCompare(b.threadId,'en',{numeric:true}))){
    const age=now-Date.parse(n.verifiedAt);
    if(age<0||age>7*DAY)continue;
    const slugs=[...new Set(matcher.matchThreadTitle(n.title).map(m=>m.slug))];
    if(!slugs.length)continue;
    rows.push(n);
    for(const slug of slugs)(artists[slug] ||= []).push(n);
  }
  Object.values(artists).forEach(list=>list.sort(byActivity));
  return {state:{schemaVersion:1,rows,negative:[...negative].filter(([,at])=>now-Date.parse(at)<DAY).map(([threadId,checkedAt])=>({threadId,checkedAt}))},public:{schemaVersion:1,enabled:true,artists}};
}
if(require.main===module){
  const [mode,indexPath,inputA,inputB,output]=process.argv.slice(2),read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
  if(mode==='plan')fs.writeFileSync(output,JSON.stringify(plan(read(indexPath),read(inputA),read(inputB)),null,2)+'\n');
  else if(mode==='finalize'){
    const result=finalize(read(indexPath),read(inputA),read(inputB));
    fs.mkdirSync(output,{recursive:true});
    fs.writeFileSync(output+'/state.json',JSON.stringify(result.state,null,2)+'\n');
    fs.writeFileSync(output+'/discussions.json',JSON.stringify(result.public,null,2)+'\n');
  }else throw Error('Invalid mode');
}
module.exports={plan,finalize};
