const {test}=require('node:test'),assert=require('node:assert/strict');
const {selectDiscussions}=require('./discovery-preview');
const rec=(canonicalName,slug,fields={})=>({canonicalName,slug,ambiguityClass:'distinctive',...fields});
const index={artists:[rec('Iron Maiden','iron-maiden'),rec('The Black Crowes','the-black-crowes'),rec('The Obsessed','the-obsessed'),rec('Deicide','deicide'),rec('Fish','fish'),rec('Bread','bread'),rec('Hidden Artist','hidden',{hideFromArtistIndex:true})]};
const now=Date.parse('2027-01-01T10:00:00Z');
const thread=(id,title,fields={})=>({threadId:String(id),title,url:'https://electriceye.freeforums.net/thread/'+id+'/topic',boardId:4,verifiedAt:new Date(now).toISOString(),status:'public-board-verified',textScope:'public-unquoted-post-text',...fields});
test('title matches outrank opening and reply matches per artist, without storing bodies',()=>{
 const r=selectDiscussions(index,[thread(1,'The Black Crowes live'),thread(2,'Festival discussion',{openingText:'The Black Crowes and Iron Maiden were great.'}),thread(3,'New interviews',{openingText:'I interviewed The Obsessed.'}),thread(4,'Other discussion',{replyTexts:['I saw Iron Maiden.','Iron Maiden were wonderful.','The band Deicide was brilliant.','The band Deicide was brilliant.','The band Deicide performed later.']})],now);
 assert.deepEqual(r.artists['the-black-crowes'].map(x=>[x.threadId,x.matchType]),[['1','title']]);
 assert.deepEqual(r.artists['iron-maiden'].map(x=>[x.threadId,x.matchType]),[['2','opening-post'],['4','repeated-replies']]);
 assert.deepEqual(r.artists['the-obsessed'].map(x=>[x.threadId,x.matchType]),[['3','opening-post']]);
 assert.deepEqual(r.artists.deicide.map(x=>[x.threadId,x.matchType]),[['4','repeated-replies']]);
 assert.equal(r.publicationEnabled,false);
 assert(!JSON.stringify(r).includes('I interviewed'));
 assert(!JSON.stringify(r).includes('replyTexts'));
});
test('unverified boards, stale rows, unknown names, standalone common words and duplicate replies do not produce links',()=>{
 const r=selectDiscussions(index,[
 thread(1,'Random',{boardId:12,openingText:'Iron Maiden'}),
 thread(2,'Expired',{verifiedAt:new Date(now-8*86400000).toISOString(),openingText:'Iron Maiden'}),
 thread(3,'Unverified',{status:'candidate-board-unverified',openingText:'Iron Maiden'}),
 thread(4,'Not unquoted',{textScope:undefined,openingText:'Iron Maiden'}),
 thread(5,'Everyday chat',{openingText:'Fish and Bread. Pet Shop Boys and Hidden Artist.'}),
 thread(6,'Tangent',{replyTexts:['Iron Maiden are great.','Iron Maiden are great.']})
 ],now);
 assert.deepEqual(Object.keys(r.artists),[]);
});
