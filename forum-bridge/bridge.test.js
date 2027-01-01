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
  const mk=(tag,classes=[],parent=null)=>({tag,tagName:tag.toUpperCase(),nodeType:1,childNodes:[],classes,parent,dataset:{},closest(sel){for(let el=this;el;el=el.parent)if(sel.split(',').some(s=>{s=s.trim();return s[0]==='.'?el.classes.includes(s.slice(1)):s===el.tag;}))return el;return null;}});
  const msg=mk('div',['message']), q=mk('div',['quote'],msg), sig=mk('div',['signature'],msg), anchor=mk('a',[],msg);
  const tn=(nodeValue,parentElement)=>({nodeType:3,nodeValue,parentElement,replacement:null,replaceWith(f){this.replacement=f.items;}});
  const first=tn('Black Sabbath and Metallica',msg), second=tn('Black Sabbath again',msg), quoted=tn('AC/DC',q), signed=tn('AC/DC',sig), linked=tn('AC/DC',anchor);
  msg.childNodes=[first,mk('br',[],msg),second,q,sig,anchor];q.childNodes=[quoted];sig.childNodes=[signed];anchor.childNodes=[linked];anchor.textContent='AC/DC';
  const doc={location:{pathname:'/thread/1/test',href:'https://electriceye.freeforums.net/thread/1/test'},
    querySelectorAll(s){return s==='.message'?[msg]:[{href:'https://electriceye.freeforums.net/board/11/general-music-discussion',closest:()=>null}];},
    createTreeWalker(){let i=0;const list=[first,second,quoted,signed,linked];return {nextNode(){this.currentNode=list[i++];return this.currentNode;}};},
    createDocumentFragment(){return {items:[],append(a){this.items.push(a);}};},
    createTextNode(t){return tn(t,null);},createElement(t){return mk(t);}
  };
  for (const invalid of [
    slug=>'https://www.electriceyerock.com/artist/'+slug+'/',
    slug=>'https://archive.electriceyerock.com/not-an-artist/'+slug+'/',
    slug=>'https://archive.electriceyerock.com/artist/wrong-slug/',
    slug=>'https://archive.electriceyerock.com/artist/'+slug+'/?unexpected=1'
  ]) {
    assert.equal(linkMessages(doc,matcher,invalid),0);
    assert.equal(first.replacement,null);
    delete msg.dataset.eeArtistProcessed;
  }
  assert.equal(linkMessages(doc,matcher,slug=>'https://archive.electriceyerock.com/artist/'+slug+'/'),2);
  assert.deepEqual(first.replacement.filter(x=>x.tag==='a').map(x=>x.href),['https://archive.electriceyerock.com/artist/black-sabbath/','https://archive.electriceyerock.com/artist/metallica/']);
  for(const n of [second,quoted,signed,linked])assert.equal(n.replacement,null);
  doc.querySelectorAll=()=>[{href:'https://electriceye.freeforums.net/board/99/unrecognized',closest:()=>null}];
  assert.equal(linkMessages(doc,matcher,()=>{throw Error('must not link');}),0);
});
test('artist page native search is opt-in and uses canonical name only',()=>{
  const fs=require('node:fs'),vm=require('node:vm');
  const source=fs.readFileSync('concert_calendar/static/artist-page.js','utf8');
  const fn=source.slice(source.indexOf('  function renderForumSearch('),source.indexOf('  function render()'));
  const mk=()=>({children:[],append(el){this.children.push(el);}});
  const m=mk(),window={},document={createElement:mk};
  const text=(parent,tag,value)=>{const node={tag,textContent:value};parent.append(node);return node;};
  const render=vm.runInNewContext(fn+'\nrenderForumSearch',{window,document,URL,text});
  render(m,{n:'Black Sabbath'},'black-sabbath');assert.equal(m.children.length,0);
  window.ElectricEyeForumSearch={enabled:true,path:'/search/results',queryParam:'test_query',fixedParams:{test_type:'thread'}};
  render(m,null,'pet-shop-boys');assert.equal(m.children.length,0);
  render(m,{n:'Hidden',hideFromArtistIndex:true},'hidden');assert.equal(m.children.length,0);
  render(m,{n:'Black Sabbath'},'black-sabbath');
  assert.equal(m.children.length,1);
  assert.equal(m.children[0].href,'https://electriceye.freeforums.net/search/results?test_type=thread&test_query=Black+Sabbath');
});

test('compact projections preserve hidden ambiguity and strict homonyms',()=>{
  const compact={schemaVersion:1,format:'ee-forum-dictionary',records:[
    ['a','Same Name','distinctive',0,[],[]],['b','Same Name','distinctive',1,[],[]],
    ['hicham','Hicham','ambiguous',0,[],[]],['fish','Fish','distinctive',0,[],[]],
    ['black-sabbath','Black Sabbath','distinctive',0,[],[]]]};
  const m=makeMatcher(compact);
  assert.deepEqual(m.match('Same Name, the singer Hicham').map(x=>x.slug),[]);
  assert.deepEqual(m.match('Fish’s latest album and Black Sabbath').map(x=>x.slug),['fish','black-sabbath']);
  assert.throws(()=>makeMatcher({schemaVersion:1,format:'ee-forum-dictionary',records:[['a']]}));
});
test('authorized remote registry renders only the indexed artist, without Blogger configuration',()=>{
  const fs=require('node:fs'),vm=require('node:vm');
  const source=fs.readFileSync('concert_calendar/static/artist-page.js','utf8');
  const fn=source.slice(source.indexOf('  function renderForumSearch('),source.indexOf('  function render()'));
  const mk=tag=>({tag,children:[],append(el){this.children.push(el);},setAttribute(){},addEventListener(){}});
  const m=mk('main'),window={},document={createElement:mk};
  const text=(parent,tag,value)=>{const node=mk(tag);node.textContent=value;parent.append(node);return node;};
  const render=vm.runInNewContext(fn+'\nrenderForumDiscussions',{window,document,URL,text});
  const valid={status:'public-board-verified',boardId:11,title:'Black Sabbath discussion',url:'https://electriceye.freeforums.net/thread/1/black-sabbath',threadId:'1',verifiedAt:new Date().toISOString()};
  const data={schemaVersion:1,enabled:true,artists:{'black-sabbath':[valid,
    {...valid,threadId:'2',url:'https://electriceye.freeforums.net/thread/2/other',status:'candidate-board-unverified'},
    {...valid,threadId:'3',url:'https://electriceye.freeforums.net/thread/3/stale',verifiedAt:'2000-01-01'},
    {...valid,threadId:'4',url:'https://electriceye.freeforums.net/thread/4/nonmusic',boardId:12}]}};
  render(m,{n:'Black Sabbath'},'black-sabbath',{...data,enabled:false});
  assert.equal(m.children.length,0);
  render(m,{n:'Pet Shop Boys'},'pet-shop-boys',data);assert.equal(m.children.length,0);
  render(m,{n:'Black Sabbath'},'black-sabbath',data);
  assert.equal(m.children[0].tag,'section');
  assert.equal(m.children[0].children[0].textContent,'From the Electric Eye Forum');
  assert.equal(m.children[0].children[1].children.length,1);
  assert.equal(m.children[0].children[1].children[0].children[0].href,valid.url);
});

test('live breadcrumb only, not hidden navigation dropdown',()=>{
  const {isMusicThread}=require('./bridge');
  const doc={location:{pathname:'/thread/7891/new-electric-eye-interviews',href:'https://electriceye.freeforums.net/thread/7891/new-electric-eye-interviews'}};
  const actual=(board)=>({href:'/board/'+board+'/example',closest:()=>null});
  const hidden={href:'/board/11/general-music-discussion',closest:()=>({})};
  doc.querySelectorAll=()=>[actual(12),hidden];
  assert.equal(isMusicThread(doc),false);
  doc.querySelectorAll=()=>[actual(11),hidden];
  assert.equal(isMusicThread(doc),true);
});
test('realistic artist mentions with conservative musical context',()=>{
  const m=makeMatcher({artists:[rec('Atheist','atheist'),rec('The Obsessed','the-obsessed'),rec('The Darts','the-darts'),rec('Fish','fish'),rec('Bread','bread')]});
  assert.deepEqual(m.match('technical death metal pioneers Atheist, The Obsessed and The Darts').map(x=>x.slug),['atheist','the-obsessed','the-darts']);
  assert.deepEqual(m.match('An atheist eats Fish and Bread.').map(x=>x.slug),[]);
});
test('bootstrap falls back to authoritative raw index and exposes only status',async()=>{
  const fs=require('node:fs'),vm=require('node:vm');
  const source=fs.readFileSync('forum-bridge/proboards-bootstrap.js','utf8');
  const statuses=[],calls=[],warnings=[];
  const document={readyState:'complete',documentElement:{setAttribute(k,v){assert.equal(k,'data-ee-forum-bridge');statuses.push(v);}},querySelector:()=>({})};
  const window={ElectricEyeForumBridge:{postBoardMode:()=>'music',makeMatcher:x=>x,linkMessages:(doc,matcher,route)=>{assert.equal(route('the-obsessed'),'https://archive.electriceyerock.com/artist/the-obsessed/');return 4;}}};
  vm.runInNewContext(source,{window,document,AbortController,setTimeout,clearTimeout,console:{warn(...args){warnings.push(args);}},fetch:async(url,opts)=>{calls.push(url);assert.equal(opts.credentials,'omit');if(calls.length===1)throw new Error('test network failure');return {ok:true,json:async()=>({artists:[]})};}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(statuses,['installed','loading-index-1','loading-index-2','linked-4']);
  assert.equal(calls.length,2);
  assert.equal(warnings.length,1);
});

test('structured concert lines use exact performer fields, not venue names or substrings',()=>{
  const m=makeMatcher({artists:[
    rec('The Pretty Reckless','the-pretty-reckless'), rec('Fish','fish'),rec('Bread','bread'),rec('Yes','yes'),
    rec('Black Sabbath','black-sabbath'),rec('Amoeba Music','amoeba-music'),rec('A+B','a-b'),
    rec('Shared Name','shared-one'),rec('Shared Name','shared-two'),rec('Hidden Artist','hidden',{hideFromArtistIndex:true}),
    rec('Ambiguous Artist','ambiguous',{ambiguityClass:'ambiguous'}),rec('Fish + Yes','hidden-pair',{hideFromArtistIndex:true})
  ]});
  const names=s=>m.matchPostLine(s).map(x=>x.slug);
  assert.deepEqual(names('7/1/26 The Pretty Reckless @ Amoeba Music'),['the-pretty-reckless']);
  assert.deepEqual(names('01/07/2026 – The Pretty Reckless + Fish + Unknown Support + Yes @ Black Sabbath'),['the-pretty-reckless','fish','yes']);
  assert.deepEqual(names('2026-07-01 A+B + Black Sabbath @ Amoeba Music'),['a-b','black-sabbath']);
  assert.deepEqual(names('The Pretty Reckless @ Amoeba Music'),['the-pretty-reckless']);
  assert.deepEqual(names('7/1/26 Fish + Yes @ Amoeba Music'),[]);
  assert.deepEqual(names('7/1/26 Shared Name + Hidden Artist + Ambiguous Artist + Pet Shop Boys @ Black Sabbath'),[]);
  assert.deepEqual(names('7/1/26 Tribute to The Pretty Reckless + fish @ Black Sabbath'),[]);
  assert.deepEqual(names('Fish @ market'),[]);
  assert.deepEqual(names('Fish @ Black Sabbath'),[]);
  assert.deepEqual(names('Unknown Artist @ Black Sabbath'),[]);
  assert.deepEqual(names('I saw Black Sabbath @ Amoeba Music'),['black-sabbath']);
  assert.deepEqual(names('the pretty reckless people are eating Fish and Bread'),[]);
  assert.deepEqual(m.match('7/1/26 The Pretty Reckless @ Amoeba Music').map(x=>x.slug),['amoeba-music']);
  const line='7/1/26 The Pretty Reckless + Yes @ Amoeba Music';
  for(const x of m.matchPostLine(line)) assert.equal(line.slice(x.start,x.end),x.text);
});

test('both boards have no count ceiling; duplicates, inline formatting and venue links remain protected',()=>{
  const make=(tag,classes=[],parent=null)=>({nodeType:1,tagName:tag.toUpperCase(),tag,parent,classes,dataset:{},childNodes:[],closest(sel){
    for(let n=this;n;n=n.parent)if(sel.split(',').some(s=>{s=s.trim();return s[0]==='.'?n.classes.includes(s.slice(1)):s===n.tag;}))return n;return null;
  }});
  const tn=(nodeValue)=>({nodeType:3,nodeValue,replacement:null,replaceWith(f){this.replacement=f.items;}});
  const artists=Array.from({length:300},(_,i)=>rec('Distinct Artist '+i,'artist-'+i));
  const m=makeMatcher({artists:[...artists,rec('The Pretty Reckless','the-pretty-reckless'),rec('Fish','fish'),rec('Black Sabbath','black-sabbath')]});
  assert.equal(m.matchPostLine('7/1/26 '+artists.map(a=>a.canonicalName).join(' + ')+' @ Black Sabbath').length,300);
  for (const board of [4,11]) {
    const msg=make('div',['message']), bold=make('b',[],msg), venue=make('a',[],msg);
    const date=tn('7/1/26 '), headliner=tn('The Pretty Reckless'), tail=tn(' + Fish @ '), plain=tn(artists.map(a=>a.canonicalName).join(', ')+'\nDistinct Artist 0');
    bold.childNodes=[headliner];venue.textContent='Black Sabbath';venue.childNodes=[tn('Black Sabbath')];
    msg.childNodes=[date,bold,tail,venue,make('br',[],msg),plain];
    const doc={location:{pathname:'/thread/1/test',href:'https://electriceye.freeforums.net/thread/1/test'},
      querySelectorAll(s){return s==='.message'?[msg]:[{href:'/board/'+board+'/music',closest:()=>null}];},
      createDocumentFragment(){return {items:[],append(a){this.items.push(a);}};},
      createTextNode:tn,createElement:make
    };
    const route=slug=>'https://archive.electriceyerock.com/artist/'+slug+'/';
    assert.equal(linkMessages(doc,m,route,{maxPerMessage:8}),302);
    assert.equal(headliner.replacement.find(x=>x.tag==='a').href,route('the-pretty-reckless'));
    assert.equal(tail.replacement.find(x=>x.tag==='a').href,route('fish'));
    assert.equal(plain.replacement.filter(x=>x.tag==='a').length,300);
    assert.equal(venue.childNodes[0].replacement,null);
    assert.equal(linkMessages(doc,m,route),0);
  }
});

test('concert billing conjunction variants preserve whole identities and resolve separate artists',()=>{
  const m=makeMatcher({artists:[
    rec('Bruce Springsteen','bruce-springsteen',{aliases:['Bruce Springsteen and The E Street Band']}),
    rec('The E Street Band','the-e-street-band',{hideFromArtistIndex:true}),
    rec('Florence + The Machine','florence-the-machine'),
    rec('Nick Cave & The Bad Seeds','nick-cave-the-bad-seeds'),
    rec('Nick Cave','nick-cave'),rec('The Bad Seeds','the-bad-seeds'),
    rec('Earl Sweatshirt','earl-sweatshirt'),rec('Mike','mike'),
    rec('Black Sabbath','black-sabbath'),rec('Fish','fish'),rec('Yes','yes'),
    rec('Fish and Yes','hidden-pair',{hideFromArtistIndex:true}),
    rec('Conflicting Band','conflict-one',{aliases:['Joint and Act']}),
    rec('Conflicting Other Band','conflict-two',{aliases:['Joint & Act']}),
    rec('Joint','joint'),rec('Act','act'),
    rec('Other Pair','other-pair',{aliases:['Joint and Another Act']}),
    rec('Hidden Other Pair','hidden-other-pair',{aliases:['Joint & Another Act'],hideFromArtistIndex:true}),
    rec('Another Act','another-act')
  ]});
  const names=s=>m.matchPostLine(s).map(x=>x.slug);
  for (const name of ['Bruce Springsteen','Bruce Springsteen & The E Street Band','Bruce Springsteen and The E Street Band','Bruce Springsteen & the E Street Band']) {
    const line='7/1/26 '+name+' @ Black Sabbath';
    assert.deepEqual(names(line),['bruce-springsteen']);
    const hit=m.matchPostLine(line)[0];assert.equal(line.slice(hit.start,hit.end),name);
  }
  assert.deepEqual(names('7/1/26 Bruce Springsteen & Unknown Backing Band @ Black Sabbath'),['bruce-springsteen']);
  assert.deepEqual(names('7/1/26 Bruce Springsteen & The E Street Band + Earl Sweatshirt & Mike @ Black Sabbath'),['bruce-springsteen','earl-sweatshirt','mike']);
  assert.deepEqual(names('7/1/26 Earl Sweatshirt and Mike @ Black Sabbath'),['earl-sweatshirt','mike']);
  assert.deepEqual(names('7/1/26 Nick Cave and The Bad Seeds @ Black Sabbath'),['nick-cave-the-bad-seeds']);
  assert.deepEqual(names('7/1/26 Florence + The Machine @ Black Sabbath'),['florence-the-machine']);
  assert.deepEqual(names('7/1/26 Fish & Yes @ Black Sabbath'),[]);
  assert.deepEqual(names('7/1/26 Joint  and Act @ Black Sabbath'),[]);
  assert.deepEqual(names('7/1/26 Joint  & Another Act @ Black Sabbath'),[]);
  assert.deepEqual(names('7/1/26 Joint and Act @ Black Sabbath'),['conflict-one']);
  assert.deepEqual(names('7/1/26 The E Street Band @ Black Sabbath'),[]);
  assert.deepEqual(names('Fish and bread in Asia. Yes, okay.'),[]);
  assert.deepEqual(names('Bruce Springsteen & The E Street Band'),['bruce-springsteen']);
});

test('post-only omission of The is structural and safeguards common words and hidden collisions',()=>{
  const m=makeMatcher({artists:[
    rec('The Black Crowes','the-black-crowes'),rec('The Wildhearts','the-wildhearts'),
    rec('The Rolling Stones','the-rolling-stones'),rec('The Pretty Reckless','the-pretty-reckless'),
    rec('The Black Keys','the-black-keys'),rec('The The','the-the'),
    rec('The Fish','the-fish'),rec('Fish','fish'),
    rec('The Shared Act','the-shared-act'),rec('Hidden Act','hidden-act',{aliases:['The Shared Act'],hideFromArtistIndex:true}),
    rec('The Nick Cave & The Bad Seeds','the-nick-cave-the-bad-seeds'),
    rec('The Doors','the-doors'),rec('Black Sabbath','black-sabbath')
  ]});
  const names=s=>m.matchPostLine(s).map(x=>x.slug);
  for(const name of ['Black Crowes','The Black Crowes','Rolling Stones','Wildhearts','Pretty Reckless','Black Keys']) {
    const expected={'Black Crowes':'the-black-crowes','The Black Crowes':'the-black-crowes','Rolling Stones':'the-rolling-stones','Wildhearts':'the-wildhearts','Pretty Reckless':'the-pretty-reckless','Black Keys':'the-black-keys'}[name];
    const line='7/1/26 '+name+' @ Black Sabbath';
    assert.deepEqual(names(line),[expected]);
    const hit=m.matchPostLine(line)[0];assert.equal(line.slice(hit.start,hit.end),name);
  }
  assert.deepEqual(names('I saw Black Crowes last night.'),['the-black-crowes']);
  assert.deepEqual(names('The Black Crowes and Black Crowes'),['the-black-crowes','the-black-crowes']);
  assert.deepEqual(names('the black crowes and the black keys'),['the-black-crowes']);
  assert.deepEqual(names('black crowes flew overhead; I played the Black Keys.'),[]);
  assert.deepEqual(names('The band Wildhearts performed.'),['the-wildhearts']);
  assert.deepEqual(names('I need the Black Keys and the Doors painted.'),[]);
  assert.deepEqual(names('7/1/26 Shared Act @ Black Sabbath'),[]);
  assert.deepEqual(names('7/1/26 Fish @ Black Sabbath'),['fish']);
  assert.deepEqual(names('7/1/26 The @ Black Sabbath'),[]);
  assert.deepEqual(names('7/1/26 Nick Cave and The Bad Seeds @ Black Sabbath'),['the-nick-cave-the-bad-seeds']);
  assert.deepEqual(m.match('Black Crowes tour').map(x=>x.slug),[]);
});

test('trailing-date concert rows resolve slash-separated performers and exclude location fields',()=>{
  const m=makeMatcher({artists:[
    rec('Clutch','clutch'),rec('Corrosion of Conformity','corrosion-of-conformity'),
    rec('The Pretty Reckless','the-pretty-reckless'),rec('The Black Crowes','the-black-crowes'),
    rec('AC/DC','ac-dc'),rec('Earth, Wind & Fire','earth-wind-fire'),
    rec('Aztec','aztec'),rec('San Antonio','san-antonio'),rec('Texas','texas'),
    rec('Bruce Springsteen','bruce-springsteen',{aliases:['Bruce Springsteen and The E Street Band']}),
    rec('Fish','fish'),rec('Bread','bread'),rec('Hidden Artist','hidden',{hideFromArtistIndex:true})
  ]});
  const names=s=>m.matchPostLine(s).map(x=>x.slug);
  const line='Clutch / Corrosion Of Conformity / J.D. Pinkus, Aztec, San Antonio 4/29/26';
  assert.deepEqual(names(line),['clutch','corrosion-of-conformity']);
  for(const x of m.matchPostLine(line)) assert.equal(line.slice(x.start,x.end),x.text);
  assert.deepEqual(names('The Pretty Reckless / Black Crowes, Aztec, San Antonio 4/29/26'),['the-pretty-reckless','the-black-crowes']);
  assert.deepEqual(names('Bruce Springsteen & The E Street Band / AC/DC, Aztec, San Antonio, Texas 2026-04-29'),['bruce-springsteen','ac-dc']);
  assert.deepEqual(names('Clutch / Earth, Wind & Fire, Aztec, San Antonio, 4/29/2026'),['clutch','earth-wind-fire']);
  assert.deepEqual(names('Earth, Wind & Fire, Aztec, San Antonio 4/29/26'),['earth-wind-fire']);
  assert.deepEqual(names('Unknown / Hidden Artist, Aztec, San Antonio 4/29/26'),[]);
  assert.deepEqual(names('Clutch / Fish / bread, Aztec, San Antonio 4/29/26'),['clutch','fish']);
  assert.deepEqual(names('4/29/26 Clutch / Corrosion of Conformity @ Aztec'),['clutch','corrosion-of-conformity']);
  assert.deepEqual(names('Clutch / Corrosion of Conformity @ Aztec'),['clutch','corrosion-of-conformity']);
  assert.deepEqual(names('the clutch in my car needs replacing; fish and bread'),[]);
  assert.deepEqual(m.match(line).map(x=>x.slug),['corrosion-of-conformity','san-antonio']);
});

test('existing artist anchor contributes lineup context without itself being rewritten',()=>{
  const make=(tag,classes=[],parent=null)=>({nodeType:1,tagName:tag.toUpperCase(),tag,parent,classes,dataset:{},childNodes:[],closest(sel){
    for(let n=this;n;n=n.parent)if(sel.split(',').some(s=>{s=s.trim();return s[0]==='.'?n.classes.includes(s.slice(1)):s===n.tag;}))return n;return null;
  }});
  const tn=(nodeValue)=>({nodeType:3,nodeValue,replacement:null,replaceWith(f){this.replacement=f.items;}});
  const msg=make('div',['message']), anchor=make('a',[],msg);
  const first=tn('Clutch / '), last=tn(' / J.D. Pinkus, Aztec, San Antonio 4/29/26');
  anchor.textContent='Corrosion Of Conformity';anchor.href='https://archive.electriceyerock.com/artist/corrosion-of-conformity/';anchor.childNodes=[tn(anchor.textContent)];
  msg.childNodes=[first,anchor,last];
  const m=makeMatcher({artists:[rec('Clutch','clutch'),rec('Corrosion of Conformity','corrosion-of-conformity'),rec('Aztec','aztec'),rec('San Antonio','san-antonio')]});
  const doc={location:{pathname:'/thread/1/test',href:'https://electriceye.freeforums.net/thread/1/test'},
    querySelectorAll(s){return s==='.message'?[msg]:[{href:'/board/4/concerts',closest:()=>null}];},
    createDocumentFragment(){return {items:[],append(a){this.items.push(a);}};},
    createTextNode:tn,createElement:make
  };
  assert.equal(linkMessages(doc,m,slug=>'https://archive.electriceyerock.com/artist/'+slug+'/'),1);
  assert.equal(first.replacement.find(x=>x.tag==='a').href,'https://archive.electriceyerock.com/artist/clutch/');
  assert.equal(anchor.childNodes[0].replacement,null);
  assert.equal(last.replacement,null);
  assert.deepEqual(m.matchPostLine('Clutch / Fish, Shop, Home 99/99/99'),[]);
});

test('precise live context, explicit festival lineups and timetables unlock ambiguous artists only in relevant fields',()=>{
  const m=makeMatcher({artists:[
    rec('Overkill','overkill'),rec('Monolord','monolord'),rec('GA-20','ga-20'),rec('Queensrÿche','queensryche'),
    rec('Accept','accept'),rec('Decapitated','decapitated'),rec('Mayhem','mayhem'),rec('Deicide','deicide'),
    rec('Wargasm','wargasm'),rec('The Pretty Reckless','the-pretty-reckless'),
    rec('The Tedeschi Trucks Band','the-tedeschi-trucks-band',{aliases:['Tedeschi Trucks Band']}),
    rec('The Doors','the-doors'),rec('AC/DC','ac-dc'),rec('Lorna Shore','lorna-shore'),rec('Napalm Death','napalm-death'),
    rec('Armored Saint','armored-saint'),rec('Fish','fish'),rec('Bread','bread'),rec('Mainstage','mainstage'),
    rec('The Black Keys','the-black-keys',{aliases:['Black Keys']})
  ]});
  const names=line=>m.matchPostLine(line).map(x=>x.slug);
  assert.deepEqual(names("I guess if I was to pick 5 bands I'd wanna see in one single day it'd be: Môtley / Priest / Armored Saint / Overkill / Lorna Shore"),['armored-saint','overkill','lorna-shore']);
  const rows=["Wrong.","The top 5 bands you'd want to see are:","Antichrist Siege Machine","Vitriol","Napalm Death","Monolord","Me and That Man","Overkill","I have not seen","Fish"];
  assert.deepEqual(m.matchPostLines(rows).map(h=>h.map(x=>x.slug)),[[],[],[],[],['napalm-death'],['monolord'],[],['overkill'],[],[]]);
  assert.deepEqual(m.matchPostLines(["The bands I'd want to see are:",null,"Fish","Bread"]).flat().map(x=>x.slug),[]);
  assert.deepEqual(m.matchPostLines(["The bands I'd want to see are:","Fish","I have a car","Bread"]).flat().map(x=>x.slug),[]);
  assert.deepEqual(names('Great set by GA-20, a blues trio from Boston.'),['ga-20']);
  assert.deepEqual(names('Tedeschi Trucks Band - great'),['the-tedeschi-trucks-band']);
  assert.deepEqual(names('AC/DC played NotreDame stadium last night. The Pretty Reckless opened.'),['ac-dc','the-pretty-reckless']);
  assert.deepEqual(names('AC/DC played NotreDame stadium last night. The doors opened.'),['ac-dc']);
  assert.deepEqual(names('I saw her a few weeks later open for Wargasm, it was pretty wild.'),['wargasm']);
  assert.deepEqual(names('Decapitated, Mayhem and Deicide are playing on 3 different days, unfortunately.'),['decapitated','mayhem','deicide']);
  assert.deepEqual(names('At 23:50 on the Altar Stage, I will catch Deicide, then move quickly.'),['deicide']);
  assert.deepEqual(names('At 15:05 on Mainstage 1, I will shoot Queensrÿche, then move quickly.'),['queensryche']);
  assert.deepEqual(names('At 16:45 on Mainstage 1, I will cover Accept, then move quickly.'),['accept']);
  assert.deepEqual(names('15:05-15:50 - QUEENSRŸCHE - Mainstage 1'),['queensryche']);
  assert.deepEqual(names('16:45-17:35 ACCEPT Mainstage 1'),['accept']);
  assert.deepEqual(names('16:45-17:35 - Unknown - Mainstage'),[]);
  assert.deepEqual(names('Accept that this is overkill. Mayhem ensued.'),[]);
  assert.deepEqual(names('Queensrÿche'),['queensryche']);
  assert.deepEqual(names('QUEENSRŸCHE'),['queensryche']);
  assert.deepEqual(names('queensrÿche'),['queensryche']);
  assert.deepEqual(names('queensrÿche @ Mainstage'),['queensryche']);
  assert.deepEqual(names('7/1/26 queensrÿche @ Mainstage'),['queensryche']);
  assert.deepEqual(names('16:45-17:35 THE PRETTY RECKLESS Temple Stage'),['the-pretty-reckless']);
  assert.deepEqual(names('The doors opened for business and I need Black Keys painted.'),[]);
  assert.deepEqual(names('We are shopping for Fish and Bread.'),[]);
  assert.deepEqual(m.match('15:05-15:50 - QUEENSRŸCHE - Mainstage 1').map(x=>x.slug),[]);
});

test('reviewed forum spelling never bypasses identity ambiguity; pagination does not affect board eligibility',()=>{
  const {isMusicThread}=require('./bridge');
  for(const page of [1,2,20])assert.equal(isMusicThread({location:{pathname:'/thread/6050/french-hellfest-june',href:'https://electriceye.freeforums.net/thread/6050/french-hellfest-june?page='+page},querySelectorAll:()=>[{href:'/board/4/concerts',closest:()=>null}]}),true);
  const hidden=makeMatcher({artists:[rec('Queensrÿche','queensryche',{hideFromArtistIndex:true})]});
  assert.deepEqual(hidden.matchPostLine('Queensrÿche'),[]);
  const collision=makeMatcher({artists:[rec('Queensrÿche','queensryche'),rec('Queensrÿche','other-queensryche')]});
  assert.deepEqual(collision.matchPostLine('Queensrÿche'),[]);
});

test('reviewed distinctive spellings are safe in posts while animal, platform and common-word names retain context requirements',()=>{
  const m=makeMatcher({artists:[rec('Eyehategod','eyehategod'),rec('Helloween','helloween'),rec('Mastodon','mastodon'),rec('Down','down',{ambiguityClass:'common_word'})]});
  const names=line=>m.matchPostLine(line).map(x=>x.slug);
  assert.deepEqual(names('Eyehategod and Helloween'),['eyehategod','helloween']);
  assert.deepEqual(names('EYEHATEGOD helloween'),['eyehategod','helloween']);
  assert.deepEqual(names('Eyehategodish and Helloweenish'),[]);
  assert.deepEqual(names('I joined Mastodon. A mastodon fossil was found. Down the road.'),[]);
  assert.deepEqual(names('The band Mastodon and the band Down'),['mastodon','down']);
  assert.deepEqual(names('15:05-15:50 - MASTODON - Mainstage 1'),['mastodon']);
  assert.deepEqual(names('16:45-17:35 - DOWN - Mainstage 1'),['down']);
  assert.deepEqual(m.match('Eyehategod and Helloween').map(x=>x.slug),[]);
  const collision=makeMatcher({artists:[rec('Eyehategod','eyehategod'),rec('Eyehategod','other-owner',{hideFromArtistIndex:true})]});
  assert.deepEqual(collision.matchPostLine('Eyehategod'),[]);
});

test('four explicit board policies, with unknown, conflicting or foreign breadcrumbs failing closed',()=>{
  const {postBoardMode,isMusicThread}=require('./bridge');
  const doc=(ids,href='https://electriceye.freeforums.net/thread/42/example?page=2')=>({
    location:{pathname:new URL(href).pathname,href},
    querySelectorAll:()=>ids.map(id=>({href:'/board/'+id+'/example',closest:()=>null}))
  });
  for (const id of [4,6,11]) assert.equal(postBoardMode(doc([id])),'music');
  assert.equal(postBoardMode(doc([12])),'mixed');
  assert.equal(postBoardMode(doc([99])),null);
  assert.equal(postBoardMode(doc([])),null);
  assert.equal(postBoardMode(doc([4,12])),null);
  assert.equal(postBoardMode(doc([4],'https://other.example/thread/42/example')),null);
  assert.equal(postBoardMode(doc([4],'https://electriceye.freeforums.net/board/4/example')),null);
  assert.equal(isMusicThread(doc([6])),false);
  assert.equal(isMusicThread(doc([12])),false);
  const hidden=doc([12]);
  hidden.querySelectorAll=()=>[{href:'/board/12/example',closest:()=>null},{href:'/board/4/music',closest:()=>({})}];
  assert.equal(postBoardMode(hidden),'mixed');
});

test('mixed-topic board requires positive musical context except reviewed distinctive canonical names',()=>{
  const m=makeMatcher({artists:[
    rec('Black Sabbath','black-sabbath'),rec('The Rolling Stones','the-rolling-stones'),
    rec('Eyehategod','eyehategod'),rec('Metallica','metallica'),rec('Queensrÿche','queensryche'),
    rec('Mastodon','mastodon'),rec('Fish','fish'),rec('Bread','bread'),rec('Accept','accept'),
    rec('Hidden Band','hidden',{hideFromArtistIndex:true}),rec('Shared Name','shared-a'),rec('Shared Name','shared-b')
  ]});
  const names=(line,mode='mixed')=>m.matchPostLines([line],mode)[0].map(x=>x.slug);
  assert.deepEqual(names('Black Sabbath and Rolling Stones','music'),['black-sabbath','the-rolling-stones']);
  assert.deepEqual(names('Black Sabbath and Rolling Stones'),[]);
  assert.deepEqual(names('Eyehategod, Metallica and Queensrÿche'),['eyehategod','metallica','queensryche']);
  assert.deepEqual(names('I joined Mastodon. Fish and Bread. Accept our offer.'),[]);
  assert.deepEqual(names('The band Black Sabbath and the band Fish'),['black-sabbath','fish']);
  assert.deepEqual(names('Mastodon’s latest album'),['mastodon']);
  assert.deepEqual(names('7/1/26 Fish @ market'),[]);
  assert.deepEqual(names('Fish / Bread, Market, Home 7/1/26'),[]);
  assert.deepEqual(names('16:00-17:00 - Fish - Market'),[]);
  assert.deepEqual(names('16:00-17:00 - ACCEPT - Mainstage 1'),['accept']);
  assert.deepEqual(names('Bands I want to see: Black Sabbath / Mastodon / Fish'),['black-sabbath','mastodon','fish']);
  assert.deepEqual(m.matchPostLines(['Bands I want to see:','Fish','Black Sabbath',null,'Bread'],'mixed').flat().map(x=>x.slug),['fish','black-sabbath']);
  assert.deepEqual(names('The band Hidden Band and the band Shared Name'),[]);
});
test('DOM linking applies the correct policy per section without changing stored content',()=>{
  const m=makeMatcher({artists:[rec('Black Sabbath','black-sabbath'),rec('Eyehategod','eyehategod')]});
  const route=slug=>'https://archive.electriceyerock.com/artist/'+slug+'/';
  for(const [board,expected] of [[4,2],[6,2],[11,2],[12,1],[99,0]]) {
    const node={nodeType:3,nodeValue:'Black Sabbath and Eyehategod',replacement:null,replaceWith(f){this.replacement=f.items;}};
    const msg={nodeType:1,tagName:'DIV',childNodes:[node],dataset:{},closest:()=>null};
    const doc={location:{pathname:'/thread/1/test',href:'https://electriceye.freeforums.net/thread/1/test?page=2'},
      querySelectorAll(s){return s==='.message'?[msg]:[{href:'/board/'+board+'/example',closest:()=>null}];},
      createDocumentFragment(){return {items:[],append(a){this.items.push(a);}};},
      createTextNode(t){return {nodeValue:t};},createElement(tag){return {tag,dataset:{}};}
    };
    assert.equal(linkMessages(doc,m,route),expected);
    assert.equal(node.nodeValue,'Black Sabbath and Eyehategod');
    if(board===12)assert.deepEqual(node.replacement.filter(x=>x.tag==='a').map(x=>x.href),[route('eyehategod')]);
  }
});

test('reverse title matching shares structured music rules without a blanket common-word exemption',()=>{
  const m=makeMatcher({artists:[
    rec('GA-20','ga-20'),rec('The Black Crowes','the-black-crowes'),
    rec('The Tedeschi Trucks Band','the-tedeschi-trucks-band',{aliases:['Tedeschi Trucks Band']}),
    rec('Iron Maiden','iron-maiden'),rec('Deicide','deicide'),rec('Fish','fish'),rec('Bread','bread'),
    rec('Queensrÿche','queensryche'),rec('New Morning','new-morning')
  ]});
  const names=s=>m.matchThreadTitle(s).map(x=>x.slug);
  assert.deepEqual(names('GA-20 @ New Morning, Paris - October 30, 2026'),['ga-20']);
  assert.deepEqual(names('GA-20 @ New Morning, Paris 2026-10-30'),['ga-20']);
  assert.deepEqual(names('The Black Crowes + Tedeschi Trucks Band + Whiskey Myers @ Hollywood Bowl 2026-08-17'),['the-black-crowes','the-tedeschi-trucks-band']);
  assert.deepEqual(names('Iron Maiden / Deicide'),['iron-maiden','deicide']);
  assert.deepEqual(names('Fish and Bread'),[]);
  assert.deepEqual(names('Fish @ market'),[]);
  assert.deepEqual(names('GA-20 @ New Morning - February 31, 2026'),[]);
  assert.deepEqual(names('Queensrÿche'),['queensryche']);
  assert.deepEqual(names('The French Hellfest in June'),[]);
});
