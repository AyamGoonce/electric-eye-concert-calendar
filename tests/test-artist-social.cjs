const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const {createHash,webcrypto}=require("node:crypto");
const source=fs.readFileSync(process.env.EE_ARTIST_RENDERER || path.resolve(__dirname,"../concert_calendar/static/artist-page.js"),"utf8");
class Element {
  constructor(tag){this.tagName=tag;this.children=[];this.dataset={};this.events={};this.textContent="";}
  append(...nodes){nodes.forEach(n=>{n.parentNode=this;this.children.push(n);});}
  insertBefore(node,other){if(node.parentNode)node.remove();node.parentNode=this;this.children.splice(this.children.indexOf(other),0,node);}
  remove(){if(this.parentNode){this.parentNode.children.splice(this.parentNode.children.indexOf(this),1);this.parentNode=null;}}
  setAttribute(name,value){this[name]=value;}
  addEventListener(name,fn){this.events[name]=fn;}
  querySelector(tag){return all(this,n=>n!==this && (tag.startsWith(".")?(n.className||"").split(" ").includes(tag.slice(1)):n.tagName===tag))[0]||null;}
}
function all(node,predicate){return [node,...node.children.flatMap(n=>all(n,predicate))].filter(predicate);}
function fixture(options={}){
  const mount=new Element("main");
  const groups=Array.from({length:10},(_,i)=>({date:"2026-12-"+String(i+1).padStart(2,"0"),posts:[
    {platform:"facebook",url:"https://www.facebook.com/example/posts/"+i,date:"2026-12-"+String(i+1).padStart(2,"0"),excerpt:"Test <script> post"},
    {platform:"instagram",url:"https://www.instagram.com/p/ABC"+i+"/",date:"2026-12-"+String(i+1).padStart(2,"0"),excerpt:"Instagram caption"}
  ]}));
  if(options.thumbnail) groups[9].thumbnail=options.thumbnail;
  if(options.socialThumbnail) groups[9].social_thumbnail=options.socialThumbnail;
  if(options.badUrl) groups[0].posts[0].url="https://malicious.test/path";
  const blob=Buffer.from(JSON.stringify({schema_version:1,artist_slug:options.wrongSlug?"other":"example",groups}));
  const hash=createHash("sha256").update(blob).digest("hex");
  const asset="example."+hash.slice(0,16)+".json";
  const manifest={schema_version:1,mode:"public",artists:options.noArtist?{}:{example:{sha256:hash,asset,count:10}}};
  let calls=[];
  let handlers={};
  const document={createElement:tag=>new Element(tag),getElementById:id=>id==="ee-artist-results"?mount:all(mount,n=>n.id===id)[0]||null,addEventListener:(name,fn)=>{handlers[name]=fn;}};
  const window={ElectricEyeContentIndex:{artists:options.artists||{example:{n:"Example",ar:[0]}},articles:options.articles||[{t:"Existing review",u:"/review",y:"concert_review",d:"2026-12-01"}]},ElectricEyeConcertData:options.events||[],ElectricEyeGenreData:{genres:options.genres||[],reviewGenres:options.reviewGenres||{}}};
  const fetch=async url=>{
    calls.push(url);
    if(url.includes("electric-eye-album-releases")) return {ok:false};
    if(options.failed) return {ok:false};
    if(url.endsWith("current.json")) return {ok:true,json:async()=>manifest};
    assert.ok(url.endsWith(asset));
    const b=options.badChecksum?Buffer.from("{}"):blob;
    return {ok:true,arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
  };
  vm.runInNewContext(source,{document,window,location:{search:"",pathname:"/artist/example/"},URLSearchParams,URL,Intl,Date,Set,fetch,crypto:webcrypto,TextDecoder,AbortController,setTimeout,clearTimeout});
  return {mount,handlers,calls,section:()=>all(mount,n=>n.id==="ee-social-media")[0]};
}
async function wait(f){for(let i=0;i<100;i++){if(f())return;await new Promise(r=>setTimeout(r,5));}}
test("paired links, descending dates, safe text and pagination",async()=>{
  const f=fixture();await wait(f.section);const s=f.section();assert.ok(s);const ul=s.children[1],button=s.children[2];
  assert.equal(ul.children.length,8);assert.equal(all(ul,n=>n.tagName==="time")[0].dateTime,"2026-12-10");
  assert.equal(all(ul,n=>n.tagName==="a").length,16);assert.equal(all(ul,n=>n.tagName==="p")[0].textContent,"Test <script> post");
  button.events.click();assert.equal(ul.children.length,10);assert.equal(button.hidden,true);
  f.handlers["ee:content-index-ready"]();assert.equal(f.calls.filter(u=>u.includes("electric-eye-social-public")).length,2);
});
for(const option of ["failed","badChecksum","wrongSlug","noArtist"]){
  test("preserve existing coverage: "+option,async()=>{
    const f=fixture({[option]:true});await new Promise(r=>setTimeout(r,60));
    assert.equal(f.section(),undefined);assert.ok(all(f.mount,n=>n.textContent==="Existing review").length);
  });
}
test("reject unsafe platform URLs",async()=>{
  const f=fixture({badUrl:true});await wait(f.section);const s=f.section();
  s.children[2].events.click();assert.equal(s.children[1].children.length,9);
});

test("article image requests an uncropped higher-resolution variant",async()=>{
  const original="https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c-rw/photo.jpg";
  const f=fixture({thumbnail:{url:original,source:"Electric Eye article photograph",article_url:"https://www.electriceyerock.com/2026/12/example.html"}});
  await wait(f.section);
  const photo=all(f.section(),n=>n.tagName==="img")[0];
  assert.ok(photo);
  assert.equal(photo.src,"https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s640/photo.jpg");
  assert.equal(photo.loading,"lazy");
  photo.onerror();
  assert.equal(photo.src,original);
});
test("unsafe thumbnail hosts remain excluded",async()=>{
  const f=fixture({thumbnail:{url:"https://malicious.test/s72-c/photo.jpg",source:"Electric Eye article photograph",article_url:"https://www.electriceyerock.com/2026/12/example.html"}});
  await wait(f.section);
  assert.equal(all(f.section(),n=>n.tagName==="img").length,0);
});

test("uses a recent Meta CDN preview for its own post",async()=>{
  const url="https://scontent.cdninstagram.com/v/t51.2885-15/photo.jpg?oe=abcdef&oh=signed";
  const f=fixture({socialThumbnail:{url,platform:"instagram",post_url:"https://www.instagram.com/p/ABC9/"}});
  await wait(f.section);
  const photo=all(f.section(),n=>n.tagName==="img")[0];
  assert.ok(photo);assert.equal(photo.src,url);assert.equal(photo.referrerPolicy,"no-referrer");
});
test("rejects foreign preview URLs and credentials",async()=>{
  for (const url of ["https://evil.test/photo.jpg","https://scontent.cdninstagram.com/photo.jpg?access_token=secret"]) {
    const f=fixture({socialThumbnail:{url,platform:"instagram",post_url:"https://www.instagram.com/p/ABC9/"}});
    await wait(f.section);assert.equal(all(f.section(),n=>n.tagName==="img").length,0);
  }
});

test("expired social preview falls back to uncropped article photograph",async()=>{
  const f=fixture({socialThumbnail:{url:"https://scontent.cdninstagram.com/photo.jpg?oe=expired",platform:"instagram",post_url:"https://www.instagram.com/p/ABC9/"},
    thumbnail:{url:"https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c-rw/photo.jpg",source:"Electric Eye article photograph",article_url:"https://www.electriceyerock.com/2026/12/example.html"}});
  await wait(f.section);
  const photo=all(f.section(),n=>n.tagName==="img")[0];
  photo.onerror();
  const fallback=all(f.section(),n=>n.tagName==="img");
  assert.equal(fallback.length,1);
  assert.match(fallback[0].src,/\/s640\//);
});

test("official profile icons use verified identity and reject cross-platform or wrong slug records", async()=>{
  const mount=new Element("main");
  const document={createElement:tag=>new Element(tag),getElementById:id=>id==="ee-artist-results"?mount:null,addEventListener(){}};
  const artist={n:"Example",ar:[],identity:{appleArtistId:"12345",appleIdentityConfidence:"HIGH"}};
  const window={ElectricEyeContentIndex:{artists:{example:artist},articles:[]},ElectricEyeConcertData:[],ElectricEyeGenreData:{genres:[]}};
  const link=(url,confidence="verified")=>({url,confidence,evidence:["official source"],source:"Editorial review"});
  const payload={schemaVersion:1,artists:{example:{name:"Example",anchors:{apple:"12345"},links:{
    website:link("https://example.test/"),facebook:link("https://www.facebook.com/example"),
    instagram:link("https://www.instagram.com/example"),appleMusic:link("https://music.apple.com/us/artist/example/12345"),
    youtube:link("https://www.youtube.com/channel/UCfy-C9TYYPR7WWV4TQwszow")}}}};
  let calls=0;
  const fetch=async url=>{
    if(url.includes("artist-links-public")){calls++;return {ok:true,json:async()=>payload};}
    return {ok:false};
  };
  vm.runInNewContext(source,{document,window,location:{search:"",pathname:"/artist/example/"},URLSearchParams,URL,Intl,Date,Set,fetch,AbortController,setTimeout,clearTimeout});
  const icons=()=>all(mount,n=>(n.className||"").split(" ").includes("ee-external-icon"));
  await wait(()=>icons().length===5);
  assert.equal(icons().length,5);
  assert.equal(calls,1);
  assert.ok(icons().every(n=>n["aria-label"]&&n.rel==="noopener noreferrer"));
  assert.equal(icons()[3].href,"https://music.apple.com/us/artist/example/12345?at=1010lScn&app=music&ct=ee-artist-index&ls=1");
});
test("profile feed conflicts and unsafe URLs cannot replace the reviewed catalogue",async()=>{
  for (const bad of ["name","anchor","url","confidence"]) {
    const mount=new Element("main");
    const document={createElement:tag=>new Element(tag),getElementById:id=>id==="ee-artist-results"?mount:null,addEventListener(){}};
    const window={ElectricEyeContentIndex:{artists:{example:{n:"Example",ar:[],identity:{appleArtistId:"12345",appleIdentityConfidence:"HIGH"}}},articles:[]},ElectricEyeConcertData:[],ElectricEyeGenreData:{genres:[]}};
    const record={name:bad==="name"?"Homonym":"Example",anchors:{apple:bad==="anchor"?"999":"12345"},links:{facebook:{url:"https://evil.test/facebook",confidence:"verified",evidence:["x"]},appleMusic:{url:"https://music.apple.com/artist/999",confidence:"verified",evidence:["x"]},instagram:{url:"https://instagram.com/example",confidence:"uncertain",evidence:["x"]}}};
    const fetch=async url=>url.includes("artist-links-public")?{ok:true,json:async()=>({schemaVersion:1,artists:{example:record}})}:{ok:false};
    vm.runInNewContext(source,{document,window,location:{search:"",pathname:"/artist/example/"},URLSearchParams,URL,Intl,Date,Set,fetch,AbortController,setTimeout,clearTimeout});
    await new Promise(r=>setTimeout(r,20));
    const icons=all(mount,n=>(n.className||"").includes("ee-external-icon"));
    assert.deepEqual(icons.map(n=>n.href),["https://music.apple.com/artist/12345?at=1010lScn&app=music&ct=ee-artist-index&ls=1"],bad);
  }
});


test("visual header uses the latest named editorial subject instead of a newer incidental article",async()=>{
  const base="https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/";
  const f=fixture({artists:{example:{n:"Example",al:["Éxample"],ar:[0,1]}},articles:[
    {t:"Other artist",u:"/other",y:"news",d:"2027-01-01",im:base+"other.jpg"},
    {t:"Éxample at the venue",u:"/review",y:"concert_review",d:"2026-12-01",im:base+"example.jpg"}
  ],genres:[{name:"Metal",artists:["Example"]},{name:"Heavy Metal",parent:"Metal",directArtists:["Example"]}],reviewGenres:{example:{direct:["Heavy Metal"],filter:["Heavy Metal","Metal"]}}});
  const header=f.mount.querySelector(".ee-hero");
  assert.equal(header.querySelector("h1").textContent,"Éxample");
  const photo=header.querySelector(".ee-hero-photo");
  assert.equal(photo.href,"/review");
  assert.equal(photo.querySelector("img").src,base.replace("s72-c","s1600")+"example.jpg");
  photo.querySelector("img").onerror();
  assert.equal(photo.querySelector("img").src,base+"example.jpg");
  assert.deepEqual(header.querySelector(".ee-genre-tags").children.map(n=>n.href),["/genre/metal/","/genre/heavy-metal/"]);
  const cards=all(f.mount,n=>(n.className||"")==="ee-card-photo");
  assert.equal(cards.length,2);
  assert.match(cards[0].querySelector("img").src,/\/s900\//);
  await wait(f.section);
  assert.ok(f.mount.querySelector(".ee-section-nav").children.some(n=>n.href==="#ee-social-media"));
});
test("canonical reviewed genre membership does not fall back to another identity's name or aliases",()=>{
  const f=fixture({artists:{example:{n:"Example",al:["Homonym"],ar:[0]}},genres:[
    {name:"Black Metal",artists:["Homonym"],directArtists:["Homonym"]},
    {name:"Jazz",artists:["Example"],directArtists:["Example"]}
  ],reviewGenres:{homonym:{direct:["Black Metal"],filter:["Black Metal"]}}});
  assert.equal(f.mount.querySelector(".ee-genre-tags"),null);
  const c=fixture({artists:{},events:[{h:"Example",d:"2027-01-01",i:"example-event",v:"Venue"}],genres:[
    {name:"Jazz",artists:["Example"]},{name:"Black Metal",artists:["Homonym"]}
  ]});
  assert.deepEqual(c.mount.querySelector(".ee-genre-tags").children.map(n=>n.href),["/genre/jazz/"]);
});
test("album-only history uses an uncropped cover, and a calendar-only record has a compact header",()=>{
  const f=fixture({artists:{example:{n:"Example",ar:[0]}},articles:[
    {t:"Example album",u:"/album",y:"album_review",d:"2026-12-01",im:"https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/cover.jpg"}
  ]});
  assert.ok(f.mount.querySelector(".ee-cover-photo"));
  const c=fixture({artists:{},events:[{h:"Example",d:"2027-01-01",i:"example-event",v:"Venue"}]});
  assert.match(c.mount.querySelector(".ee-hero").className,/ee-hero-no-image/);
  assert.equal(c.mount.querySelector(".ee-hero-photo"),null);
  assert.equal(c.mount.querySelector(".ee-section-nav").children[0].textContent,"Upcoming Concerts");
  assert.ok(all(c.mount,n=>n.href&&n.href.endsWith("#event-example-event")).length);
});

test("video hero upgrades the same YouTube ID and accepts only a decoded high-resolution image",()=>{
  const f=fixture({articles:[{t:"Example (video)",u:"/video",y:"other",d:"2026-12-01",
    im:"https://img.youtube.com/vi/lUOTxfyd8Yk/default.jpg"}]});
  const hero=f.mount.querySelector(".ee-hero-photo");
  const img=hero.querySelector("img");
  assert.equal(img.src,"https://img.youtube.com/vi/lUOTxfyd8Yk/maxresdefault.jpg");
  assert.equal(img.hidden,true);
  img.naturalWidth=1280;img.naturalHeight=720;img.onload();
  assert.equal(img.hidden,false);
  assert.equal(hero.href,"/video");
});

test("video hero rejects tiny HTTP-200 placeholders and falls through to the next ranked article",()=>{
  const f=fixture({artists:{example:{n:"Example",ar:[0,1,2]}},articles:[
    {t:"Example (video)",u:"/video",y:"concert_review",d:"2026-12-04",im:"https://img.youtube.com/vi/lUOTxfyd8Yk/default.jpg"},
    {t:"Other artist",u:"/other",y:"news",d:"2026-12-03",im:"https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/other.jpg"},
    {t:"Example live",u:"/live",y:"concert_review",d:"2026-12-02",im:"https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/live.jpg"}
  ]});
  let image=f.mount.querySelector(".ee-hero-photo").querySelector("img");
  image.naturalWidth=120;image.naturalHeight=90;image.onload();
  assert.equal(image.src,"https://img.youtube.com/vi/lUOTxfyd8Yk/hq720.jpg");
  image.naturalWidth=480;image.naturalHeight=360;image.onload();
  const next=f.mount.querySelector(".ee-hero-photo");
  assert.equal(next.href,"/live");
  assert.match(next.querySelector("img").src,/\/s1600\/live.jpg$/);
  assert.equal(next.querySelector(".ee-photo-caption").textContent,"Example live");
  assert.equal(all(f.mount,n=>n.className==="ee-hero-photo").length,1);
});

test("video-only hero falls back to compact header when both high-res requests fail",()=>{
  const f=fixture({articles:[{t:"Example video",u:"/video",y:"other",d:"2026-12-01",
    im:"https://i.ytimg.com/vi/lUOTxfyd8Yk/default.jpg"}]});
  const image=f.mount.querySelector(".ee-hero-photo").querySelector("img");
  image.onerror();
  assert.match(image.src,/hq720.jpg$/);
  image.onerror();
  assert.equal(f.mount.querySelector(".ee-hero-photo"),null);
  assert.match(f.mount.querySelector(".ee-hero").className,/ee-hero-no-image/);
  assert.ok(all(f.mount,n=>n.href==="/video").length);
});

test("latest concert review of the artist takes precedence over newer news and album reviews",()=>{
  const base="https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/";
  const f=fixture({artists:{example:{n:"Example",ar:[0,1,2,3]}},articles:[
    {t:"Example announces a tour",u:"/news",y:"news",d:"2027-01-01",im:base+"news.jpg"},
    {t:"Example album",u:"/album",y:"album_review",d:"2026-12-31",im:base+"album.jpg"},
    {t:"Example live",u:"/live",y:"concert_review",d:"2026-12-30",im:base+"live.jpg"},
    {t:"Example old concert",u:"/old",y:"concert_review",d:"2026-12-01",im:base+"old.jpg"}
  ]});
  assert.equal(f.mount.querySelector(".ee-hero-photo").href,"/live");
});
test("non-news artwork comes before news even when older; news-only artists are still supported",()=>{
  const base="https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/";
  const news={t:"Example news",u:"/news",y:"news",d:"2027-01-01",im:base+"news.jpg"};
  const album={t:"Example album",u:"/album",y:"album_review",d:"2026-12-01",im:base+"album.jpg"};
  const f=fixture({artists:{example:{n:"Example",ar:[0,1]}},articles:[news,album]});
  assert.equal(f.mount.querySelector(".ee-hero-photo").href,"/album");
  const img=f.mount.querySelector(".ee-hero-photo").querySelector("img");
  img.onerror();img.onerror();
  assert.equal(f.mount.querySelector(".ee-hero-photo").href,"/news");
  const onlyNews=fixture({articles:[news]});
  assert.equal(onlyNews.mount.querySelector(".ee-hero-photo").href,"/news");
});

test("related cards use exact relationship evidence and reserve genre peers; social stays above them",async()=>{
  const artists={
    example:{n:"Example",ar:[0],da:[0],identity:{members:["Pat Person"],formerMembers:["Adrian Person"],searchLinks:["False Match"]}},
    adrian:{n:"Adrian Person",ar:[1],identity:{}},
    side:{n:"Side Project",ar:[1],identity:{associatedActs:["Example"]}},
    shared:{n:"Shared Band",ar:[1],identity:{members:["Pat Person"]}},
    peer:{n:"Genre Peer",ar:[1]},
    peer2:{n:"Other Peer",ar:[1]},
    wrong:{n:"False Match",ar:[1]},
    hidden:{n:"Hidden Artist",identity:{hideFromArtistIndex:true,associatedActs:["Example"]}}
  };
  const articles=[{t:"Example review",u:"/review",y:"concert_review",d:"2026-12-01"},
    {t:"Peer review",u:"/other",y:"concert_review",d:"2025-01-01",im:"https://blogger.googleusercontent.com/img/b/a/s72/cover.jpg"}];
  const f=fixture({artists,articles,genres:[{name:"Progressive Rock",parent:"Rock",directArtists:["Example","Genre Peer","Other Peer"]}]});
  await wait(f.section);
  const related=all(f.mount,n=>n.id==="ee-related-artists")[0];
  assert.ok(related);
  const links=all(related,n=>n.tagName==="a" && n.textContent);
  assert.deepEqual(links.map(n=>n.href),["/artist/adrian/","/artist/side/","/artist/shared/","/artist/peer/","/artist/peer2/"]); 
  assert.ok(all(related,n=>n.textContent==="Former member").length);
  assert.ok(all(related,n=>n.textContent==="Shared member · Pat Person").length);
  assert.equal(f.mount.children.at(-1),related);
  assert.ok(!links.some(n=>n.href.includes("wrong")||n.href.includes("hidden")));
});

test("photo gallery samples direct reviews across shows, paginates and puts related artists last",async()=>{
  const photos=Array.from({length:6},(_,i)=>"https://blogger.googleusercontent.com/img/a"+i+"/s900/photo.jpg");
  const article=(name,idx)=>({t:name,u:"https://www.electriceyerock.com/2026/12/"+idx+".html",y:"concert_review",d:"2026-12-0"+idx,gp:photos.map((p,i)=>p.replace("/img/","/img/"+idx+"/"))});
  const articles=[article("Show 1",1),article("Show 2",2),article("Show 3",3),article("Incidental four",4)];
  articles[2].gp.push("https://unsafe.example/photo.jpg");
  const artists={example:{n:"Example",ar:[0,1,2,3],da:[0,1,2],identity:{associatedActs:["Peer"]}},peer:{n:"Peer",ar:[3]}};
  const f=fixture({artists,articles});
  await wait(f.section);
  const gallery=all(f.mount,n=>n.id==="ee-live-photography")[0];
  assert.ok(gallery);
  const ul=gallery.children[1], button=gallery.children[2];
  assert.equal(ul.children.length,12);
  assert.deepEqual(ul.children.slice(0,3).map(n=>n.children[0].href),[articles[2].u,articles[2].u,articles[2].u]);
  assert.ok(ul.children.some(n=>n.children[0].href===articles[0].u));
  assert.ok(ul.children.some(n=>n.children[0].href===articles[1].u));
  button.events.click();assert.equal(ul.children.length,18);assert.ok(button.hidden);
  assert.ok(!all(gallery,n=>n.tagName==="a").some(n=>n.href===articles[3].u));
  assert.ok(all(gallery,n=>n.tagName==="img").every(n=>n.loading==="lazy"));
  const sections=f.mount.children.filter(n=>n.tagName==="section");
  assert.deepEqual(sections.slice(-3).map(n=>n.id),["ee-social-media","ee-live-photography","ee-related-artists"]);
});

test("no gallery for incidental, news-only, or unsafe images",()=>{
  const f=fixture({artists:{example:{n:"Example",ar:[0,1],da:[1]}},articles:[
    {t:"Other",u:"https://www.electriceyerock.com/2026/12/other.html",y:"concert_review",d:"2026-12-01",gp:["https://blogger.googleusercontent.com/img/a/s900/photo.jpg"]},
    {t:"News",u:"https://www.electriceyerock.com/2026/12/news.html",y:"news",d:"2026-12-01",gp:["https://blogger.googleusercontent.com/img/a/s900/photo.jpg"]}
  ]});
  assert.equal(all(f.mount,n=>n.id==="ee-live-photography").length,0);
  assert.equal(all(f.mount,n=>n.id==="ee-related-artists").length,0);
});

test("related cards show six initially and expose additional typed matches without duplication",()=>{
  const artists={example:{n:"Example",ar:[0],identity:{members:["Member 1","Member 2","Member 3","Member 4","Member 5","Member 6","Member 7"]}}};
  for(let i=1;i<=7;i++)artists["member-"+i]={n:"Member "+i,ar:[0]};
  artists.peer={n:"Peer",ar:[0]};artists.peer2={n:"Peer 2",ar:[0]};
  const f=fixture({artists,genres:[{name:"Progressive Rock",parent:"Rock",directArtists:["Example","Peer","Peer 2"]}]});
  const section=all(f.mount,n=>n.id==="ee-related-artists")[0];
  const ul=section.children[1],button=section.children[2];
  assert.equal(ul.children.length,6);
  assert.ok(all(ul,n=>n.href==="/artist/peer/").length);
  button.events.click();assert.equal(ul.children.length,9);assert.ok(button.hidden);
  const links=all(ul,n=>n.tagName==="a" && n.textContent).map(n=>n.href);
  assert.equal(new Set(links).size,9);
});

test("ad code is inert on candidates, unapproved pages and missing consent APIs",()=>{
  const start=source.indexOf("  function prepareArchiveAd(");
  const end=source.indexOf("  function render() {",start);
  assert.ok(start>=0&&end>start);
  const snippet=source.slice(start,end);
  const live={protocol:"https:",hostname:"archive.electriceyerock.com",pathname:"/artist/example/",search:""};
  let cmpCalls=0;
  const cmp=()=>{cmpCalls++};
  function trial(location, dataset, window) {
    const mount={dataset:{...dataset}};
    vm.runInNewContext(snippet+"\nprepareArchiveAd(mount,'example');",{mount,location,window});
    return mount.dataset;
  }
  const enabled={eeAdClient:"ca-pub-1234567890123456",eeAdSlot:"1234567890"};
  assert.equal(trial(live,{}, {__tcfapi:cmp}).archiveAdRequested,undefined);
  assert.equal(trial({...live,pathname:"/proof/candidates/123/artist/example/"},enabled,{__tcfapi:cmp}).archiveAdRequested,undefined);
  assert.equal(trial({...live,hostname:"other.example"},enabled,{__tcfapi:cmp}).archiveAdRequested,undefined);
  assert.equal(trial({...live,search:"?artist=other"},enabled,{__tcfapi:cmp}).archiveAdRequested,undefined);
  assert.equal(trial(live,enabled,{}).archiveAdRequested,undefined);
  assert.equal(cmpCalls,0);
  assert.equal(trial(live,enabled,{__tcfapi:cmp}).archiveAdRequested,"1");
  assert.equal(cmpCalls,1);
});

test("gallery rotates the daily sample, pins newest performance and publication, and admits future photos",()=>{
  const start=source.indexOf("  function rotate(values,offset)");
  const end=source.indexOf("  function renderLivePhotography(",start);
  assert.ok(start>=0&&end>start);
  const fn=vm.runInNewContext(source.slice(start,end)+"\ngalleryCandidates;",{galleryPhotoUrl:x=>x});
  const mk=(i,d,pd)=>({u:"https://www.electriceyerock.com/2026/12/show"+i+".html",y:"concert_review",d,pd,gp:Array.from({length:12},(_,j)=>"photo-"+i+"-"+j)});
  const articles=[mk(1,"2026-12-01","2026-12-01"),mk(2,"2025-01-01","2026-12-22"),mk(3,"2026-01-01","2026-01-01"),mk(4,"2024-01-01","2024-01-01")];
  const artist={da:[0,1,2,3]};
  const a=fn({articles},artist,20000),b=fn({articles},artist,20001);
  assert.equal(a.length,48);assert.equal(new Set(a.map(x=>x.url)).size,48);
  assert.ok(a.slice(0,3).every(x=>x.article===articles[0]));
  assert.ok(a.slice(3,5).every(x=>x.article===articles[1]));
  assert.notDeepEqual(a.slice(0,12).map(x=>x.url),b.slice(0,12).map(x=>x.url));
  articles.push(mk(5,"2027-01-01","2027-01-02"));artist.da.push(4);
  const future=fn({articles},artist,20002);
  assert.ok(future.slice(0,3).every(x=>x.article===articles[4]));
  assert.ok(future.some(x=>x.article===articles[0]));
});
test("legacy Blogger photos use equals-size URL without a filename",()=>{
  const f=fixture({artists:{example:{n:"Example",ar:[0],da:[0]}},articles:[{
    t:"Example live",u:"https://www.electriceyerock.com/2022/03/example.html",d:"2022-03-16",y:"concert_review",
    gp:["https://blogger.googleusercontent.com/img/a/AVvXsExample_123=w640-h426"]
  }]});
  const gallery=all(f.mount,n=>n.id==="ee-live-photography")[0];
  assert.ok(gallery);assert.equal(all(gallery,n=>n.tagName==="img")[0].src,"https://blogger.googleusercontent.com/img/a/AVvXsExample_123=s900");
});

test("shared candidate list is authoritative, even when empty, and preserves article images",()=>{
  const base="https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/";
  const articles=[
    {t:"Example @ Venue",u:"/review",y:"concert_review",d:"2026-12-01",im:base+"original.jpg"},
    {t:"Other",u:"/chosen",y:"news",d:"2026-12-02",im:base+"other.jpg"}
  ];
  const f=fixture({artists:{example:{n:"Example",ar:[0,1],da:[0],hc:[{id:1,im:base+"reviewed.jpg"}]}},articles});
  assert.equal(f.mount.querySelector(".ee-hero-photo").href,"/chosen");
  assert.match(f.mount.querySelector(".ee-hero-photo").querySelector("img").src,/reviewed.jpg$/);
  assert.ok(all(f.mount,n=>n.tagName==="img" && (n.src||"").endsWith("original.jpg")).length);
  const c=fixture({artists:{example:{n:"Example",ar:[0,1],da:[0],hc:[]}},articles});
  assert.equal(c.mount.querySelector(".ee-hero-photo"),null);
  assert.ok(all(c.mount,n=>n.href==="/review").length);
});
test("explicit reviewed side-project source is portrait-only",()=>{
  const base="https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/";
  const articles=[
    {t:"Example @ Venue",u:"/review",y:"concert_review",d:"2026-12-01",im:base+"original.jpg"},
    {t:"Side project @ Venue",u:"/related",y:"concert_review",d:"2026-12-02",im:base+"other.jpg"}
  ];
  const f=fixture({artists:{example:{n:"Example",ar:[0],da:[0],ga:[0],hc:[{id:1,im:base+"chosen.jpg",reviewedSource:true}]}},articles});
  assert.equal(f.mount.querySelector(".ee-hero-photo").href,"/related");
  assert.match(f.mount.querySelector(".ee-hero-photo").querySelector("img").src,/chosen.jpg$/);
  assert.equal(all(f.mount,n=>n.tagName==="a" && n.href==="/related").length,1);
  const c=fixture({artists:{example:{n:"Example",ar:[0],da:[0],ga:[0],hc:[{id:1,im:base+"chosen.jpg"}]}},articles});
  assert.equal(c.mount.querySelector(".ee-hero-photo"),null);
});

test("related artist cards consume the chosen portrait rather than the newest band article",()=>{
  const base="https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/";
  const f=fixture({artists:{
    example:{n:"Example",ar:[0],hc:[],identity:{members:["Related Person"]}},
    "related-person":{n:"Related Person",ar:[0,1],hc:[{id:1,im:base+"chosen.jpg"}],identity:{}}
  },articles:[
    {t:"Example @ Venue",u:"/band",y:"concert_review",d:"2026-12-01",im:base+"band.jpg"},
    {t:"Related Person",u:"/person",y:"news",d:"2026-12-02",im:base+"other.jpg"}
  ]});
  const section=all(f.mount,n=>n.id==="ee-related-artists")[0];
  assert.ok(section);
  assert.ok(all(section,n=>n.tagName==="img" && (n.src||"").endsWith("chosen.jpg")).length);
  assert.equal(all(section,n=>n.tagName==="img" && (n.src||"").endsWith("band.jpg")).length,0);
});

test("Blogger directory uses the same reviewed selections and video fallback without borrowing a band photo",()=>{
  const html=fs.readFileSync(path.resolve(__dirname,"../docs/Electric-Eye-Search-and-Explore.html"),"utf8");
  const base="https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/";
  const video="https://img.youtube.com/vi/lUOTxfyd8Yk/default.jpg";
  const article=(t,im)=>({t,im,u:"https://www.electriceyerock.com/2026/12/test.html",y:"concert_review",d:"2026-12-01"});
  const content={artists:{example:{ar:[0,1],da:[0],hc:[{id:1,im:video},{id:0,im:base+"chosen.jpg"}]},
    blank:{ar:[0],da:[0],hc:[]},related:{ar:[0],da:[0],hc:[{id:1,im:base+"related.jpg",reviewedSource:true}]},unapproved:{ar:[0],da:[0],hc:[{id:1,im:base+"unapproved.jpg"}]}},articles:[article("Band",base+"wrong.jpg"),article("Video",video)]};
  const context={content,URL,el:(tag,cls)=>{const e=new Element(tag);e.className=cls||"";e.classList={toggle(){},add(){}};return e;}};
  const fn=html.slice(html.indexOf("  function articlePhoto("),html.indexOf("  const coverCache"));
  const graphic=html.slice(html.indexOf("  function graphic("),html.indexOf("\n  function ",html.indexOf("  function graphic(")+5));
  vm.runInNewContext(fn+graphic+";this.photo=articlePhoto;this.draw=graphic;",context);
  assert.equal(context.photo({slug:"blank"}),null);
  assert.equal(context.photo({slug:"related"}).url,base+"related.jpg");
  assert.equal(context.photo({slug:"unapproved"}),null);
  const photo=context.photo({slug:"example"});assert.equal(photo.url,video);
  const box=context.draw("Example",photo,"");
  let img=all(box,n=>n.tagName==="img")[0];
  assert.match(img.src,/maxresdefault.jpg$/);
  img.naturalWidth=120;img.naturalHeight=90;img.events.load();assert.match(img.src,/hq720.jpg$/);
  img.events.error();img=all(box,n=>n.tagName==="img")[0];
  assert.match(img.src,/chosen.jpg$/);
  assert.ok(!img.src.endsWith("wrong.jpg"));
});


test("date-aware gallery ids are authoritative, including intentionally empty lists",()=>{
  const start=source.indexOf("  function rotate(values,offset)");
  const end=source.indexOf("  function renderLivePhotography(",start);
  const fn=vm.runInNewContext(source.slice(start,end)+"\ngalleryCandidates;",{galleryPhotoUrl:x=>x});
  const mk=(i,d)=>({u:"https://www.electriceyerock.com/2026/12/show"+i+".html",y:"concert_review",d,pd:d,gp:["photo-"+i]});
  const index={articles:[mk(0,"2012-06-05"),mk(1,"2016-08-22"),mk(2,"2026-07-01")]};
  const artist={ar:[0,1,2],da:[0],ga:[1,2]};
  assert.deepEqual(Array.from(fn(index,artist,20000),r=>r.url),["photo-2","photo-1"]);
  assert.equal(fn(index,{...artist,ga:[]},20000).length,0);
  assert.deepEqual(Array.from(fn(index,{ar:[0,1,2],da:[0]},20000),r=>r.url),["photo-0"]);
});
