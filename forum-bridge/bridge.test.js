const {test} = require('node:test');
const assert = require('node:assert/strict');
const {makeMatcher, previewThreads, linkMessages} = require('./bridge.js');
const rec=(canonicalName,slug,fields={})=>({canonicalName,slug,ambiguityClass:'distinctive',...fields});
const matcher=makeMatcher({artists:[rec('Black Sabbath','black-sabbath'),rec('Sabbath','sabbath'),rec('Fish','fish'),rec('Bread','bread'),rec('Asia','asia'),rec('Yes','yes'),rec('Metallica','metallica'),rec('AC/DC','ac-dc'),rec('A-Ha','a-ha'),rec('White Lion','white-lion'),rec('Conversation','conversation',{hideFromArtistIndex:true}),rec('Shared Name','shared-a'),rec('Shared Name','shared-b'),rec('Ronnie James Dio','ronnie-james-dio',{aliases:['Dio']}),rec('Hidden Alias','hidden-alias',{hideFromArtistIndex:true,aliases:['White Lion']})]});
const names=s=>matcher.match(s).map(x=>x.slug);
test('case insensitive distinctive names and longest exact match',()=>assert.deepEqual(names('black sabbath, METALLICA and AC/DC'),['black-sabbath','metallica','ac-dc']));
test('boundaries and links',()=>assert.deepEqual(names('Black Sabbathish, https://example.com/Black-Sabbath, Metallica@example.com'),[]));
test('common words skipped',()=>assert.deepEqual(names('Fish and bread in Asia. Yes, okay.'),[]));
test('explicit contextual name only',()=>assert.deepEqual(names('The band Asia. Fish’s latest album. The singer Ronnie James Dio.'),['asia','fish','ronnie-james-dio']));
test('unknown and hidden never create matches',()=>assert.deepEqual(names('Pet Shop Boys and Conversation.'),[]));
test('colliding names, even hidden identities, are rejected',()=>assert.deepEqual(names('Shared Name and White Lion'),[]));
test('unknown alias needs exact explicit evidence',()=>assert.deepEqual(names('Dio, singer. The singer Dio.'),['ronnie-james-dio']));
test('offline RSS normalizes URLs, deduplicates IDs, rejects other hosts and unmatched titles',()=>{const result=previewThreads([{title:'Black Sabbath tour',url:'http://electriceye.freeforums.net/thread/1/black-sabbath'},{title:'Black Sabbath album',url:'https://electriceye.freeforums.net/thread/1/black-sabbath'},{title:'Pet Shop Boys',url:'https://electriceye.freeforums.net/thread/2/pet-shop-boys'},{title:'Metallica',url:'https://evil.example/thread/3/metallica'}],matcher);assert.equal(result.length,1);assert.deepEqual(result[0].artistSlugs,['black-sabbath']);assert.equal(result[0].status,'candidate-board-unverified');assert.equal(result[0].url,'https://electriceye.freeforums.net/thread/1/black-sabbath');});
test('not a thread, no DOM changes',()=>assert.equal(linkMessages({location:{pathname:'/board/11/general-music-discussion'}},matcher,()=>{throw Error('must not link');}),0));
test('forum DOM adapter checks board, skips quotes/signatures/anchors and links once per message',()=>{
  const mk=(tag,classes=[],parent=null)=>({tag,classes,parent,dataset:{},closest(sel){for(let el=this;el;el=el.parent)if(sel.split(',').some(s=>{s=s.trim();return s[0]==='.'?el.classes.includes(s.slice(1)):s===el.tag;}))return el;return null;}});
  const msg=mk('div',['message']), q=mk('div',['quote'],msg), sig=mk('div',['signature'],msg), anchor=mk('a',[],msg);
  const tn=(nodeValue,parentElement)=>({nodeValue,parentElement,replacement:null,replaceWith(f){this.replacement=f.items;}});
  const first=tn('Black Sabbath and Metallica',msg), second=tn('Black Sabbath again',msg), quoted=tn('AC/DC',q), signed=tn('AC/DC',sig), linked=tn('AC/DC',anchor);
  const doc={location:{pathname:'/thread/1/test',href:'https://electriceye.freeforums.net/thread/1/test'},
    querySelectorAll(s){return s==='.message'?[msg]:[{href:'https://electriceye.freeforums.net/board/11/general-music-discussion'}];},
    createTreeWalker(){let i=0;const list=[first,second,quoted,signed,linked];return {nextNode(){this.currentNode=list[i++];return this.currentNode;}};},
    createDocumentFragment(){return {items:[],append(a){this.items.push(a);}};},
    createTextNode(t){return tn(t,null);},createElement(t){return mk(t);}
  };
  assert.equal(linkMessages(doc,matcher,slug=>'https://www.electriceyerock.com/artist/'+slug+'/'),2);
  assert.deepEqual(first.replacement.filter(x=>x.tag==='a').map(x=>x.href),['https://www.electriceyerock.com/artist/black-sabbath/','https://www.electriceyerock.com/artist/metallica/']);
  for(const n of [second,quoted,signed,linked])assert.equal(n.replacement,null);
  doc.querySelectorAll=()=>[{href:'https://electriceye.freeforums.net/board/12/random-shiznit'}];
  assert.equal(linkMessages(doc,matcher,()=>{throw Error('must not link');}),0);
});
test('artist page native search is opt-in and uses canonical name only',()=>{
  const fs=require('node:fs'),vm=require('node:vm');
  const source=fs.readFileSync('concert_calendar/static/artist-page.js','utf8');
  const fn=source.slice(source.indexOf('  function renderForumSearch('),source.indexOf('  function render()'));
  const mk=()=>({children:[],append(el){this.children.push(el);}});
  const m=mk(),window={},document={createElement:mk};
  const render=vm.runInNewContext(fn+'\nrenderForumSearch',{window,document,URL,text(){}});
  render(m,{n:'Black Sabbath'},'black-sabbath');assert.equal(m.children.length,0);
  window.ElectricEyeForumSearch={enabled:true,queryParam:'test_query',fixedParams:{test_type:'thread'}};
  render(m,null,'pet-shop-boys');assert.equal(m.children.length,0);
  render(m,{n:'Hidden',hideFromArtistIndex:true},'hidden');assert.equal(m.children.length,0);
  render(m,{n:'Black Sabbath'},'black-sabbath');
  assert.equal(m.children[0].children[0].href,'https://electriceye.freeforums.net/search?test_type=thread&test_query=Black+Sabbath');
});
