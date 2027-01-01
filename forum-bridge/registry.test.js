const {test}=require('node:test');
const assert=require('node:assert/strict');
const {reconcile}=require('./registry');
const a=(canonicalName,slug,fields={})=>({canonicalName,slug,ambiguityClass:'distinctive',...fields});
const index=artists=>({artists});
const first=index([a('Black Sabbath','black-sabbath')]);
const items=[{title:'Black Sabbath tour',url:'http://electriceye.freeforums.net/thread/1/old-title',description:'do not retain',username:'do not retain'},{title:'Pet Shop Boys tour',url:'https://electriceye.freeforums.net/thread/2/pet-shop-boys'}];
test('retain prior candidates across feed rotation, re-evaluate new and removed canonical identities',()=>{
  const original=reconcile(first,items);
  assert.deepEqual(original.records.map(r=>r.artistSlugs),[['black-sabbath'],[]]);
  assert.ok(!JSON.stringify(original).includes('do not retain'));
  const next=reconcile(index([a('Pet Shop Boys','pet-shop-boys')]),[],original);
  assert.deepEqual(next.records.map(r=>r.artistSlugs),[[],['pet-shop-boys']]);
  assert.ok(next.records.every(r=>r.status==='candidate-board-unverified'));
});
test('rename/move resolves by thread ID and stale associations are cleared',()=>{
  const original=reconcile(first,items);
  const next=reconcile(first,[{title:'Different subject',url:'https://electriceye.freeforums.net/thread/1/new-title'}],original);
  assert.equal(next.records.length,2);
  assert.deepEqual(next.records[0].artistSlugs,[]);
  assert.equal(next.records[0].url,'https://electriceye.freeforums.net/thread/1/new-title');
});
test('explicit removals survive old stale feed and cannot resurrect',()=>{
  const removed=reconcile(first,items,undefined,{removedThreadIds:['1']});
  assert.equal(removed.records.length,1);
  assert.equal(reconcile(first,items,removed).records.length,1);
});
test('refuse conflicts and malformed previous inputs',()=>{
  assert.throws(()=>reconcile(first,[items[0],{...items[0],title:'Different title'}]));
  assert.throws(()=>reconcile(first,[],{schemaVersion:1,records:[{threadId:'1',url:'https://other.example/thread/1',title:'Invalid'}]}));
});
test('reject other hosts, member pages, and malformed titles',()=>{
  const r=reconcile(first,[{title:'Black Sabbath',url:'https://electriceye.freeforums.net/user/1'},{title:'Black Sabbath',url:'https://bad.example/thread/1/a'},{title:'Black Sabbath\nfoo',url:'https://electriceye.freeforums.net/thread/1/a'}]);
  assert.equal(r.records.length,0);
});
