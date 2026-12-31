const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const code = fs.readFileSync(path.join(__dirname, "../concert_calendar/static/artist-autolinker.js"), "utf8");
const archive = "https://archive.electriceyerock.com/artist/";
const korn = "https://www.electriceyerock.com/2026/10/korn.html";
const data = {
  artistPage: archive,
  terms: {Korn:"korn", Architects:"architects", "Fred Wesley":"fred-wesley",
    Generations:"fred-wesley", "Generations Trio":"fred-wesley", Convention:"convention",
    Hicham:"hicham", "Maggie Lindemann":"maggie-lindemann", Ghost:"ghost"},
  directArticleUrls: {"korn":korn,"maggie-lindemann":"https://evil.example/2026/04/maggie.html"},
  proseAutolinkExclusions:["hicham","ghost"],
  proseAutolinkArticleAllowlist:{"/2026/12/dendana.html":["hicham"]}
};
function run(source, href, lookup=data) {
  let replacement;
  const node = {nodeValue:source,parentElement:{closest:()=>false},replaceWith:fragment=>replacement=fragment.items};
  const doc = {documentElement:{dataset:{}},readyState:"complete",addEventListener(){},
    querySelectorAll:()=>[{}],createTreeWalker(){let done=false;return {nextNode(){if(done)return null;done=true;return node}}},
    createDocumentFragment:()=>({items:[],append(x){this.items.push(x)}}),
    createTextNode:text=>({textContent:text}),createElement:()=>({})};
  vm.runInNewContext(code,{document:doc,window:{ElectricEyeArtistLookup:lookup,location:new URL(href)},URL,NodeFilter:{SHOW_TEXT:4}});
  return {text: replacement?replacement.map(x=>x.textContent).join(""):source,
    links:(replacement||[]).filter(x=>x.href).map(x=>[x.textContent,x.href])};
}
const other = "https://www.electriceyerock.com/2026/11/another.html";
let result=run("across generations, Korn and Architects. Korn. Fred Wesley with Generations Trio. Convention.",other);
assert.equal(result.text,"across generations, Korn and Architects. Korn. Fred Wesley with Generations Trio. Convention.");
assert.deepEqual(result.links,[["Korn",korn],["Architects",archive+"architects/"],["Fred Wesley",archive+"fred-wesley/"]]);
assert.deepEqual(run("Korn and Architects",korn+"?m=1").links,[["Architects",archive+"architects/"]]);
assert.deepEqual(run("Generations are different. Generations Trio played.",other).links,[["Generations Trio",archive+"fred-wesley/"]]);
assert.deepEqual(run("architects worked on a venue. Architects played.",other).links,[["Architects",archive+"architects/"]]);
assert.deepEqual(run("Ghost, Hicham and Korn",other).links,[["Korn",korn]]);
assert.deepEqual(run("Hicham played", "https://www.electriceyerock.com/2026/12/dendana.html").links,[["Hicham",archive+"hicham/"]]);
assert.deepEqual(run("Maggie Lindemann",other).links,[["Maggie Lindemann",archive+"maggie-lindemann/"]]);
assert.deepEqual(run("Korn",other,{...data,directArticleUrls:undefined}).links,[["Korn",archive+"korn/"]]);
assert.deepEqual(run("Korn","https://electriceyerock.com/2026/10/korn.html").links,[]);
console.log("PASS: 9 autolink scenarios; exact text retained, direct/indirect destinations, self, ambiguity, allowlist, URL safety and old payload compatibility");
