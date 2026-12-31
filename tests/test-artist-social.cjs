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
  querySelector(tag){return this.children.find(n=>tag.startsWith(".")?(n.className||"").split(" ").includes(tag.slice(1)):n.tagName===tag)||null;}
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
  const window={ElectricEyeContentIndex:{artists:{example:{n:"Example",ar:[0]}},articles:[{t:"Existing review",u:"/review",y:"concert_review",d:"2026-12-01"}]},ElectricEyeConcertData:[],ElectricEyeGenreData:{genres:[]}};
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
