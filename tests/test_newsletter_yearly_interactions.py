"""Run annual browser scripts against minimal DOM doubles in Node when available."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from bs4 import BeautifulSoup
from newsletter.render import render_newsletter


@unittest.skipUnless(shutil.which("node"), "Node is not available")
class YearlyInteractionTests(unittest.TestCase):
    def run_js(self, script, source, extra=None):
        data = {"source": source, **(extra or {})}
        subprocess.run(["node", "-e", script], input=json.dumps(data),
                       text=True, check=True, capture_output=True)

    def test_filter_and_expand_actual_renderer_script(self):
        items = [{"url": f"https://www.electriceyerock.com/{i}.html",
                  "title": f"Article {i}", "date": "2026-01-01",
                  "genres": ["Rock"] if i < 10 else ["Jazz"] if i < 12 else []}
                 for i in range(13)]
        snapshot = {"frequency": "yearly", "identifier": "2026",
                    "publication_date": "2027-01-01",
                    "articles": {"concert_review": items}, "concerts": []}
        doc = BeautifulSoup(render_newsletter(snapshot), "html.parser")
        data = [json.loads(card["data-genres"]) for card in doc.select(".ee-filterable .ee-entry")]
        self.run_js(r"""
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const {source,data}=JSON.parse(fs.readFileSync(0,'utf8'));
const mk=(props={})=>({...props, on:{}, addEventListener(name,fn){this.on[name]=fn;}});
const cards=data.map(genres=>({style:{},getAttribute(){return JSON.stringify(genres)}}));
const button=mk({hidden:false,attrs:{},setAttribute(k,v){this.attrs[k]=v;},closest(s){return s==='.ee-filterable'?section:null}});
const select=mk({value:''}), status={};
const control={hidden:true,querySelector(s){return s==='select'?select:status;}};
const section={querySelector(s){return s==='.ee-genre-filter'?control:button;},querySelectorAll(){return cards;}};
const window={addEventListener(){}};window.parent=window;
const document={querySelectorAll(s){return s==='.ee-filterable'?[section]:[button];}};
vm.runInNewContext(source,{document,window});
const visible=()=>cards.filter(c=>c.style.display==='block').length;
assert.equal(visible(),8);
assert.equal(control.hidden,false);
select.value='Rock';select.on.change();
assert.equal(visible(),8);assert.equal(button.textContent,'Show all 10 articles ↓');
button.on.click();assert.equal(visible(),10);assert.equal(button.attrs['aria-expanded'],'true');
button.on.click();assert.equal(visible(),8);
select.value='Jazz';select.on.change();assert.equal(visible(),2);assert(button.hidden);
select.value='Uncategorized';select.on.change();assert.equal(visible(),1);assert(button.hidden);
select.value='';select.on.change();assert.equal(visible(),8);assert(!button.hidden);
""", doc.find_all("script")[-1].get_text(), {"data": data})

    def test_blogger_routes_and_validated_messages(self):
        loader = Path(__file__).resolve().parents[1] / "newsletter" / "blogger-loader.html"
        source = BeautifulSoup(loader.read_text(), "html.parser").script.get_text()
        self.run_js(r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const {source}=JSON.parse(fs.readFileSync(0,'utf8'));
const mk=(props={})=>({...props,on:{},addEventListener(n,f){this.on[n]=f;}});
async function simulate(search, years=[{path:'yearly/2025.html'},{path:'yearly/2026.html'},{path:'https://example.com/'}], manifestPath=null) {
 const el=mk({style:{},attrs:{},setAttribute(k,v){this.attrs[k]=v},contentWindow:{},parentNode:{insertBefore(link){el.link=link}}});
 const status={style:{},textContent:''};
 const links=Object.fromEntries(['weekly','monthly','yearly'].map(f=>[f,{attrs:{},setAttribute(k,v){this.attrs[k]=v}}]));
 const win=mk({location:{search},setTimeout(){},ElectricEyeNewsletterLatest:{latest:{path:'weekly/2026-W52.html'},editions:{weekly:{path:manifestPath||'weekly/2026-W52.html'},monthly:{path:'monthly/2026-12.html'}}}});
 const doc={getElementById(id){return id==='ee-newsletter-frame'?el:id==='ee-newsletter-status'?status:links[id.replace('ee-newsletter-','')]},createElement(){return {style:{}}},head:{appendChild(s){s.onload()}}};
 const fetch=async (url)=>{assert(url.startsWith('https://newsletter.electriceyerock.com/archives/index.json?'));return {ok:true,json:async()=>({editions:{yearly:years}})}};
 vm.runInNewContext(source,{window:win,document:doc,URLSearchParams,URL,Number,Date,encodeURIComponent,fetch});
 await new Promise(resolve=>setImmediate(resolve));
 return {el,status,win,links};
}
(async()=>{
for(const [query,path] of [['?year=2026','yearly/2026.html'],['?week=2026-W52','weekly/2026-W52.html'],['?month=2026-12','monthly/2026-12.html'],['','weekly/2026-W52.html'],['?edition=weekly','weekly/2026-W52.html'],['?edition=monthly','monthly/2026-12.html'],['?edition=yearly','yearly/2026.html']]){
 const {el,win,links}=await simulate(query);
 assert.equal(el.src,'https://newsletter.electriceyerock.com/'+path);
 const type=path.split('/')[0];
 assert.equal(links[type].attrs['aria-current'],'page');
 assert.equal(Object.values(links).filter(link=>link.attrs['aria-current']==='page').length,1);
 function message(data,origin='https://newsletter.electriceyerock.com',source=el.contentWindow){win.on.message({data,origin,source});}
 message({type:'electric-eye-newsletter-height',height:1500});
 assert.equal(el.style.height,type==='yearly'?'85vh':'1500px');
 message({type:'electric-eye-newsletter-ready'},'https://example.com');assert.notEqual(el.style.display,'block');
 message({type:'electric-eye-newsletter-ready'},'https://newsletter.electriceyerock.com',{});assert.notEqual(el.style.display,'block');
 message({type:'electric-eye-newsletter-ready'});assert.equal(el.style.display,'block');
 if(type==='yearly')assert.equal(el.link.style.display,'inline-block');
}
for(const query of ['?year=foo','?year=2026&month=2026-12','?year=9999','?year=','?week=2026-W99','?edition=yearly&year=2026','?edition=bogus']){
 const {el,status}=await simulate(query);assert.equal(el.src,undefined);assert(status.textContent.includes('Select a valid'))
}
for(const [query,years,path] of [['?edition=yearly',[],null],['?edition=yearly',[{path:'yearly/9999.html'}],null],['?edition=weekly',[],'monthly/2026-12.html']]){
 const {el,status}=await simulate(query,years,path);assert.equal(el.src,undefined);assert(status.textContent.includes('unavailable'))
}
})().catch(err=>{console.error(err);process.exitCode=1;});
""", source)
