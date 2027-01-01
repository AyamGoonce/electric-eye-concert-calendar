const {test}=require('node:test'),assert=require('node:assert/strict');
const {plan,finalize}=require('./approved-live');
const index={artists:[{slug:'black-sabbath',canonicalName:'Black Sabbath',ambiguityClass:'distinctive'}]};
const now=Date.parse('2027-01-01T10:00:00Z'), empty={schemaVersion:1,rows:[]};
const item=(id,title='Black Sabbath')=>({threadId:String(id),title,url:'https://electriceye.freeforums.net/thread/'+id+'/topic'});
const verified=(id,boardId=11,date=now,title='Black Sabbath')=>({...item(id,title),status:'public-board-verified',boardId,verifiedAt:new Date(date).toISOString()});
test('only matched current artists enter bounded verification queue',()=>{
 const p=plan(index,[item(1,'Pet Shop Boys'),...Array.from({length:10},(_,i)=>item(i+2))],empty,now);
 assert.equal(p.queue.length,4);assert.equal(p.queue[0].threadId,'2');assert.equal(p.keep.length,0);
});
test('only explicitly verified board metadata enters published registry',()=>{
 const p=plan(index,[item(1),item(2)],empty,now);
 const r=finalize(index,p,[verified(1),{threadId:'2',status:'not-public-music'}],now);
 assert.deepEqual(r.public.artists['black-sabbath'].map(x=>x.threadId),['1']);
 assert.equal(r.state.rows.length,1);assert.throws(()=>finalize(index,p,[verified(1,12),verified(2)],now));
});
test('rename and expired verification remove obsolete links; refresh budget bounded',()=>{
 const old={schemaVersion:1,rows:[verified(1,11,now-8*86400000),verified(2),verified(3,11,now-6*86400000)]};
 const p=plan(index,[item(2,'Pet Shop Boys')],old,now);
 assert.deepEqual(p.keep.map(x=>x.threadId),['3']);
 assert.deepEqual(p.queue.map(x=>x.threadId),['1','3']);
 const r=finalize(index,p,[{threadId:'1',status:'not-public-music'},verified(3)],now);
 assert.deepEqual(r.state.rows.map(x=>x.threadId),['3']);
});
test('no publication on partial results or mismatched titles; removed artists vanish',()=>{
 const p=plan(index,[item(1)],empty,now);
 assert.throws(()=>finalize(index,p,[],now));
 assert.throws(()=>finalize(index,p,[verified(1,11,now,'Other title')],now));
 const r=finalize({artists:[]},p,[verified(1)],now);
 assert.equal(Object.keys(r.public.artists).length,0);
});
test('negative verification suppresses repeated nonmusic requests for one day without storing titles',()=>{
 const p=plan(index,[item(1)],empty,now);
 const r=finalize(index,p,[{threadId:'1',status:'not-public-music'}],now);
 assert.deepEqual(r.state.negative,[{threadId:'1',checkedAt:new Date(now).toISOString()}]);
 assert.equal(plan(index,[item(1)],r.state,now+60000).queue.length,0);
 assert.equal(plan(index,[item(1)],r.state,now+86400001).queue.length,1);
});
test('dated concert title establishes exact performer context without including venue names',()=>{
 const actual={artists:[{slug:'ga-20',canonicalName:'GA-20',ambiguityClass:'distinctive'},{slug:'new-morning',canonicalName:'New Morning',ambiguityClass:'distinctive'}]};
 const title='GA-20 @ New Morning, Paris - October 30, 2026';
 const p=plan(actual,[item(7,title)],empty,now);
 assert.deepEqual(p.queue.map(x=>x.threadId),['7']);
 const r=finalize(actual,p,[verified(7,4,now,title)],now);
 assert.deepEqual(Object.keys(r.public.artists),['ga-20']);
});
test('verified latest-post date is preserved and sorts revived threads ahead of newer IDs',()=>{
 const p=plan(index,[item(1),item(9),item(10)],empty,now);
 const r=finalize(index,p,[
   {...verified(1),lastActivityAt:'2027-01-01T09:00:00Z'},
   {...verified(9),lastActivityAt:'2026-12-29T09:00:00Z'},
   {...verified(10),lastActivityAt:'2027-01-02T09:00:00Z'}
 ],now);
 assert.deepEqual(r.public.artists['black-sabbath'].map(x=>x.threadId),['1','9','10']);
 assert.equal(r.public.artists['black-sabbath'][0].lastActivityAt,'2027-01-01T09:00:00.000Z');
 assert.equal(r.public.artists['black-sabbath'][2].lastActivityAt,undefined);
 const later=now+5*86400000;
 const next=plan(index,[],r.state,later);
 const fresh=finalize(index,next,next.queue.map(x=>verified(Number(x.threadId),11,later)),later);
 assert.equal(fresh.public.artists['black-sabbath'][0].lastActivityAt,'2027-01-01T09:00:00.000Z');
});
