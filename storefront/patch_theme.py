"""Patch the existing Electric Eye Blogger theme; abort on unexpected layout."""
import argparse
import re
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT=Path(__file__).parent
def once(source,old,new):
    if source.count(old)!=1:
        raise ValueError(f"Unexpected theme template: {old[:80]!r}")
    return source.replace(old,new,1)

def patch(source):
    if 'ee-apple-storefront-client' in source:
        raise ValueError("Theme already contains the storefront selector")
    marker="<script id='ee-related-on-apple-candidate-js' type='text/javascript'>"
    client=(ROOT/"client.js").read_text()
    styles="""<style id='ee-apple-storefront-css' type='text/css'>
.ee-apple-storefront-select{flex:0 1 auto;max-width:180px;padding:5px 7px;border:1px solid #d6d3d0;background:transparent;color:inherit;font:inherit;font-size:12px}
.ee-apple-storefront-note{margin:5px 0;color:var(--meta-color,#77716b);font-size:11px}
@media(max-width:480px){.ee-apple-storefront-select{max-width:130px;font-size:11px}}
</style>
<script id='ee-apple-storefront-client' type='text/javascript'>
//<![CDATA[
"""+client+"\n//]]>\n</script>\n"
    source=once(source,marker,styles+marker)
    source=once(source,"  var context=null,postBody=null,started=false;",
        """  var context=null,postBody=null,started=false;
  var storefrontChoice={country:"fr",source:"default",preference:"auto"},effectiveStorefront="fr";
  function loadRegionalPayload(postId,country){
    return new Promise(function(resolve){
      var script=document.createElement("script"),settled=false;
      var timer=window.setTimeout(function(){finish(null);},2500);
      function finish(payload){
        if(settled)return;settled=true;window.clearTimeout(timer);
        try{delete window.__eeAppleRegionalReceive;}catch(e){window.__eeAppleRegionalReceive=undefined;}
        if(script.parentNode)script.parentNode.removeChild(script);
        resolve(window.EEAppleStorefronts.validOverlay(payload,country,postId)?payload:null);
      }
      window.__eeAppleRegionalReceive=finish;
      script.async=true;
      script.onerror=script.onload=function(){finish(null);};
      script.src="https://archive.electriceyerock.com/proof/storefronts/"+encodeURIComponent(country)+"/"+encodeURIComponent(postId)+".js?v="+String(Math.floor(Date.now()/900000));
      (document.head||document.documentElement).appendChild(script);
    });
  }
  async function resolveStorefront(){
    var api=window.EEAppleStorefronts;
    if(!api)return;
    storefrontChoice=await api.choose(window.EE_APPLE_COUNTRY_ENDPOINT||"");
    var country=storefrontChoice.country;
    if(country==="fr"||!api.supported(country))return;
    var postId=String(context.getAttribute("data-ee-post-id")||"");
    var payload=await loadRegionalPayload(postId,country);
    if(payload){
      window.__EE_APPLE_STATIC_PAYLOAD__=payload;
      effectiveStorefront=country;
    }
  }
  function addStorefrontSelector(head,heading){
    var api=window.EEAppleStorefronts;
    if(!api)return;
    var select=el("select","ee-apple-storefront-select");
    select.setAttribute("aria-label","Apple recommendations storefront");
    select.appendChild(el("option","","Automatic"));
    select.options[0].value="auto";
    Object.keys(api.markets).forEach(function(country){
      var option=el("option","",api.markets[country]);option.value=country;select.appendChild(option);
    });
    select.value=storefrontChoice.preference;
    select.addEventListener("change",function(){api.selectPreference(select.value);});
    heading.appendChild(select);
    var desired=api.markets[storefrontChoice.country]||storefrontChoice.country.toUpperCase();
    var current=api.markets[effectiveStorefront];
    var message="Storefront: "+current;
    if(storefrontChoice.country!==effectiveStorefront)message+=" · "+desired+" catalogue not ready or supported; showing France";
    else if(storefrontChoice.source==="browser")message+=" · estimated from browser settings";
    else if(storefrontChoice.source==="network")message+=" · detected from network country";
    if(effectiveStorefront!=="fr")message+=" · local catalogue coverage may be incomplete";
    var note=el("p","ee-apple-storefront-note",message);
    note.setAttribute("role","status");head.appendChild(note);
  }""")
    source=once(source,'    head.appendChild(heading);\n    head.appendChild(el("p","ee-apple-generated__disclosure","Contains affiliate links"));','    head.appendChild(heading);\n    addStorefrontSelector(head,heading);\n    head.appendChild(el("p","ee-apple-generated__disclosure","Contains affiliate links"));')
    source=once(source,'    loadStaticPayload(function(){\n      requestPage("",0).then(function(payload){render(payload);}).catch(function(){});\n    });','''    loadStaticPayload(function(){
      resolveStorefront().catch(function(){}).then(function(){
        requestPage("",0).then(function(payload){render(payload);}).catch(function(){});
      });
    });''')
    ET.fromstring(source)
    return source

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args()
    args.output.write_text(patch(args.input.read_text(encoding="utf-8")),encoding="utf-8")
