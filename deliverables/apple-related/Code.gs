var EE_APPLE_CONFIG = Object.freeze({
  enabled: true,
  blogId: "8469240496875020286",
  feedUrl: "https://www.electriceyerock.com/feeds/posts/default",
  storefront: "FR",
  searchLimit: 50,
  generationVersion: 3,
  minimumRequestIntervalMs: 10000,
  payloadCacheSeconds: 21600,
  backfillBatchSize: 1,
  spreadsheetProperty: "EE_APPLE_SPREADSHEET_ID"
});

function eeAppleSettings_() {
  var properties = PropertiesService.getScriptProperties();
  return {
    enabled: properties.getProperty("EE_APPLE_ENABLED") === "true" && EE_APPLE_CONFIG.enabled,
    spreadsheetId: properties.getProperty(EE_APPLE_CONFIG.spreadsheetProperty) || "",
    storefront: properties.getProperty("EE_APPLE_STOREFRONT") || EE_APPLE_CONFIG.storefront
  };
}

function eeApplePostAllowed_(postId) {
  var settings = eeAppleSettings_();
  return settings.enabled && /^[0-9]+$/.test(String(postId || ""));
}


var EE_APPLE_EXECUTION_DEADLINE=0;
var EE_APPLE_DISCOVERY_DIAGNOSTIC=null;
var EE_APPLE_READ_ONLY_GENERATION = false;
var EE_APPLE_READ_ONLY_LAST_REQUEST_AT = 0;
var EE_APPLE_READ_ONLY_COOLDOWN_UNTIL = 0;
var EE_APPLE_READ_ONLY_ENTITY_LAST_REQUEST_AT = 0;
function eeSetExecutionDeadline_(value){EE_APPLE_EXECUTION_DEADLINE=Number(value||0);}
function eeClearExecutionDeadline_(){EE_APPLE_EXECUTION_DEADLINE=0;}

function eeDiscoveryDiagnosticStart_(artist) {
  var diagnostic={artistKey:String((artist||{}).slug||""),canonicalName:String((artist||{}).canonicalName||""),startedAt:Date.now(),queries:[],appleCalls:0,cacheHits:0,finished:false};
  EE_APPLE_DISCOVERY_DIAGNOSTIC=diagnostic;
  return diagnostic;
}

function eeDiscoveryDiagnosticQuery_(query) {
  var diagnostic=EE_APPLE_DISCOVERY_DIAGNOSTIC;
  if(!diagnostic)return null;
  var entry={term:String((query||{}).term||""),entity:String((query||{}).entity||""),category:String((query||{}).category||""),candidateCount:0,accepted:0,rejected:0,reasons:{}};
  diagnostic.queries.push(entry);return entry;
}

function eeDiscoveryDiagnosticCandidates_(entry,response) {if(entry)entry.candidateCount=((response||{}).results||[]).length;}
function eeDiscoveryDiagnosticDecision_(entry,accepted,reason) {if(!entry)return;var key=String(reason||"UNSPECIFIED");if(accepted)entry.accepted+=1;else entry.rejected+=1;entry.reasons[key]=(entry.reasons[key]||0)+1;}
function eeDiscoveryDiagnosticAppleCall_(){if(EE_APPLE_DISCOVERY_DIAGNOSTIC)EE_APPLE_DISCOVERY_DIAGNOSTIC.appleCalls+=1;}
function eeDiscoveryDiagnosticCacheHit_(){if(EE_APPLE_DISCOVERY_DIAGNOSTIC)EE_APPLE_DISCOVERY_DIAGNOSTIC.cacheHits+=1;}
function eeDiscoveryDiagnosticEnrichment_(state){if(EE_APPLE_DISCOVERY_DIAGNOSTIC)EE_APPLE_DISCOVERY_DIAGNOSTIC.enrichment=state||null;}

function eeDiscoveryDiagnosticStopReason_(error) {
  var value=String((error&&error.code)||(error&&error.message)||"");
  if(/(?:^|_)HTTP_403(?:$|_)/.test(value))return "403";
  if(/(?:^|_)HTTP_429(?:$|_)/.test(value))return "429";
  if(value.indexOf("HEADROOM")!==-1)return "HEADROOM";
  if(value.indexOf("COOLDOWN")!==-1)return "COOLDOWN";
  return "";
}

function eeDiscoveryDiagnosticFinish_(diagnostic,status,reason,error) {
  if(!diagnostic||diagnostic.finished)return;
  diagnostic.finished=true;
  console.log(JSON.stringify({type:"APPLE_ARTIST_DISCOVERY",artistKey:diagnostic.artistKey,canonicalName:diagnostic.canonicalName,queries:diagnostic.queries,appleCalls:diagnostic.appleCalls,cacheHits:diagnostic.cacheHits,terminalStatus:String(status||""),terminalReason:String(reason||""),elapsedMs:Math.max(0,Date.now()-diagnostic.startedAt),stoppedBy:eeDiscoveryDiagnosticStopReason_(error),enrichment:diagnostic.enrichment||null}));
  if(EE_APPLE_DISCOVERY_DIAGNOSTIC===diagnostic)EE_APPLE_DISCOVERY_DIAGNOSTIC=null;
}

function eeAppleTransientCode_(code) {
  return [403,429,500,502,503,504].indexOf(Number(code))!==-1;
}

function eeAppleHttpError_(label, code) {
  var error=new Error(String(label||"APPLE_SEARCH")+"_HTTP_"+String(code));
  error.code=String(label||"APPLE_SEARCH")+"_HTTP_"+String(code);
  error.retryable=eeAppleTransientCode_(code);
  return error;
}

function eeAppleDailyQuotaError_(error) {
  return /Service invoked too many times for one day:\s*urlfetch/i.test(
    String((error && error.message) || error || "")
  );
}

function eeAppleDailyQuotaCooldown_(error) {
  if (!eeAppleDailyQuotaError_(error)) return false;

  var properties = PropertiesService.getScriptProperties();
  var existing = Number(
    properties.getProperty("EE_APPLE_COOLDOWN_UNTIL") || 0
  );
  var until = Math.max(existing, Date.now() + 86400000);

  properties.setProperty("EE_APPLE_COOLDOWN_UNTIL", String(until));
  properties.setProperty(
    "EE_APPLE_LAST_TRANSIENT_FAILURE",
    new Date().toISOString() + " URLFETCH_DAILY_QUOTA"
  );

  return true;
}

function eeAppleFetch_(url, options, label) {
  var lock=LockService.getScriptLock();
  lock.waitLock(30000);
  try{
    var properties=PropertiesService.getScriptProperties();
    var deadline=EE_APPLE_EXECUTION_DEADLINE;
    var readOnly=typeof EE_APPLE_READ_ONLY_GENERATION!=="undefined"&&EE_APPLE_READ_ONLY_GENERATION;
    var cooldown=Number(properties.getProperty("EE_APPLE_COOLDOWN_UNTIL")||0);
    if(readOnly)cooldown=Math.max(cooldown,Number(EE_APPLE_READ_ONLY_COOLDOWN_UNTIL||0));
    if(cooldown>Date.now()){var cooling=new Error("APPLE_RETRY_LATER_COOLDOWN");cooling.code="APPLE_RETRY_LATER_COOLDOWN";cooling.retryable=true;throw cooling;}
    var attempts=3,lastError=null;
    for(var attempt=0;attempt<attempts;attempt+=1){
      var last=Number(properties.getProperty("EE_APPLE_LAST_REQUEST_AT")||0);
      if(readOnly)last=Math.max(last,Number(EE_APPLE_READ_ONLY_LAST_REQUEST_AT||0));
      var throttleWait=Math.max(0,EE_APPLE_CONFIG.minimumRequestIntervalMs-(Date.now()-last));
      var backoff=attempt?Math.pow(2,attempt-1)*1200+Math.floor(Math.random()*350):0;
      var wait=Math.max(throttleWait,backoff);
      if(deadline&&Date.now()+wait+15000>=deadline){
        var headroom=new Error("APPLE_SEARCH_EXECUTION_HEADROOM");
        headroom.code="APPLE_SEARCH_EXECUTION_HEADROOM";
        headroom.retryable=true;
        throw headroom;
      }
      if(wait)Utilities.sleep(wait);
      eeDiscoveryDiagnosticAppleCall_();
      var response;
      try {
        response=UrlFetchApp.fetch(url,options);
      } catch(error) {
        if(eeAppleDailyQuotaError_(error)){
          if(!readOnly)eeAppleDailyQuotaCooldown_(error);
          throw error;
        }
        throw error;
      }
      if(readOnly){
        EE_APPLE_READ_ONLY_LAST_REQUEST_AT=Date.now();
      }else{
        properties.setProperty("EE_APPLE_CALL_COUNT",String(Number(properties.getProperty("EE_APPLE_CALL_COUNT")||0)+1));
        properties.setProperty("EE_APPLE_LAST_REQUEST_AT",String(Date.now()));
      }
      var code=response.getResponseCode();
      if(code===200)return response;
      lastError=eeAppleHttpError_(label,code);
      if(!lastError.retryable)throw lastError;
      if(!readOnly){
        properties.setProperty("EE_APPLE_LAST_TRANSIENT_FAILURE",new Date().toISOString()+" "+lastError.code);
      }
    }
    if(lastError&&lastError.retryable){
      if(readOnly)EE_APPLE_READ_ONLY_COOLDOWN_UNTIL=Date.now()+300000;
      else properties.setProperty("EE_APPLE_COOLDOWN_UNTIL",String(Date.now()+300000));
    }
    throw lastError||new Error(String(label||"APPLE_SEARCH")+"_FAILED");
  }finally{
    lock.releaseLock();
  }
}

function eeAppleSearch_(query) {
  var params={term:query.term,country:String(query.storefront||EE_APPLE_CONFIG.storefront).toLowerCase(),media:query.media,entity:query.entity,limit:Math.min(EE_APPLE_CONFIG.searchLimit,200),lang:"fr_fr",explicit:"Yes"};
  var queryString=Object.keys(params).map(function(key){return encodeURIComponent(key)+"="+encodeURIComponent(params[key]);}).join("&");
  var url="https://itunes.apple.com/search?"+queryString;
  var digest=Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256,url)).slice(0,40);
  var cache=CacheService.getScriptCache(),cacheKey="apple-search:"+digest,cached=cache.get(cacheKey);
  if(cached){eeDiscoveryDiagnosticCacheHit_();if(!(typeof EE_APPLE_READ_ONLY_GENERATION!=="undefined"&&EE_APPLE_READ_ONLY_GENERATION)){var properties=PropertiesService.getScriptProperties();properties.setProperty("EE_APPLE_CACHE_HIT_COUNT",String(Number(properties.getProperty("EE_APPLE_CACHE_HIT_COUNT")||0)+1));}return JSON.parse(cached);}
  var response=eeAppleFetch_(url,{muteHttpExceptions:true,headers:{Accept:"application/json"}},"APPLE_SEARCH");
  var value=JSON.parse(response.getContentText()),cacheText=JSON.stringify(value);
  if(cacheText.length<95000)cache.put(cacheKey,cacheText,EE_APPLE_CONFIG.payloadCacheSeconds);
  return value;
}

function eeAppleLookup_(query) {
  var ids=eeUnique_((query.ids||[]).map(String).filter(Boolean)).slice(0,200);
  if(!ids.length)return {resultCount:0,results:[]};
  var params={id:ids.join(","),country:String(query.storefront||EE_APPLE_CONFIG.storefront).toLowerCase(),entity:query.entity||"",limit:Math.min(EE_APPLE_CONFIG.searchLimit,200)};
  var queryString=Object.keys(params).filter(function(key){return params[key]!=="";}).map(function(key){return encodeURIComponent(key)+"="+encodeURIComponent(params[key]);}).join("&");
  var url="https://itunes.apple.com/lookup?"+queryString;
  var digest=Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256,url)).slice(0,40);
  var cache=CacheService.getScriptCache(),cacheKey="apple-lookup:"+digest,cached=cache.get(cacheKey);
  if(cached){eeDiscoveryDiagnosticCacheHit_();if(!(typeof EE_APPLE_READ_ONLY_GENERATION!=="undefined"&&EE_APPLE_READ_ONLY_GENERATION)){var properties=PropertiesService.getScriptProperties();properties.setProperty("EE_APPLE_CACHE_HIT_COUNT",String(Number(properties.getProperty("EE_APPLE_CACHE_HIT_COUNT")||0)+1));}return JSON.parse(cached);}
  var response=eeAppleFetch_(url,{muteHttpExceptions:true,headers:{Accept:"application/json"}},"APPLE_LOOKUP");
  var value=JSON.parse(response.getContentText()),cacheText=JSON.stringify(value);
  if(cacheText.length<95000)cache.put(cacheKey,cacheText,EE_APPLE_CONFIG.payloadCacheSeconds);
  return value;
}

function eeAppleTvHtmlDecode_(value) {
  return String(value||"")
    .replace(/&amp;/g,"&")
    .replace(/&quot;/g,'"')
    .replace(/&#39;|&apos;/g,"'")
    .replace(/&lt;/g,"<")
    .replace(/&gt;/g,">");
}

function eeAppleTvJsonDecode_(value) {
  try {
    return JSON.parse('"' + String(value||"") + '"');
  } catch(error) {
    return String(value||"")
      .replace(/\\\//g,"/")
      .replace(/\\"/g,'"')
      .replace(/\\\\/g,"\\");
  }
}

function eeAppleTvSubject_(term) {
  return String(term||"")
    .replace(/\s+(?:documentary|concert|live|film)\s*$/i,"")
    .trim();
}


var EE_APPLE_THEME_EXACT_TITLE="";
function eeAppleTvPush_(items, seen, raw, storefront, subject) {
  var id=String(raw.id||""),title=String(raw.title||"").trim(),url=String(raw.url||"").trim();
  if(!id||!title||!url||seen[id]||!subject)return;
  var description=String(raw.description||"").replace(/<[^>]+>/g," ").replace(/\s+/g," ").trim();
  var cast=eeUnique_([].concat(raw.cast||[]).concat(raw.performers||[]));
  var credits=eeUnique_([].concat(raw.directors||[]).concat(raw.credits||[]));
  var subjectNorm=eeNorm_(subject);
  var castMatch=cast.concat(credits).some(function(name){return eeNorm_(name)===subjectNorm;});
  var metadata=[description,cast.join(" "),credits.join(" ")].join(" ");
  var subjectMetadata=eeContains_(metadata,subject);
  var longForm=/documentary|documentaire|concert film|live concert|concert movie|portrait|biograph/i.test([title,description].join(" "));
  var themeTitle=String(EE_APPLE_THEME_EXACT_TITLE||""),
      exactThemeTitle=!!themeTitle&&
        eeNorm_(title)===eeNorm_(themeTitle);
  if(!exactThemeTitle&&!castMatch&&!(subjectMetadata&&longForm))return;
  seen[id]=true;
  var score=exactThemeTitle?130:(subjectMetadata&&longForm?99:97);
  var reason=exactThemeTitle
        ?"Editorial theme match: "+themeTitle+"."
        :(subjectMetadata&&longForm
          ?"Apple metadata identifies a substantial film about the article artist."
          :"Apple cast or credits identify the article artist.");
  items.push({stableId:id,title:title,canonicalAppleUrl:url,url:eeAffiliateUrl_("WATCH",url),artworkUrl:String(raw.artworkUrl||""),creator:"",mediaType:String(raw.mediaType||"Film"),description:description,cast:cast,director:credits.join(", "),storefront:String(storefront||"FR").toUpperCase(),category:"WATCH",relevanceTier:"DIRECT",relevanceScore:score,relevanceReason:reason,relationshipContext:reason,price:null,discoverySource:exactThemeTitle?"APPLE_TV_THEME_SEARCH":"APPLE_TV_PUBLIC_SEARCH",recommendationProvenance:exactThemeTitle?"THEME_WATCH":null,recommendationMode:exactThemeTitle?"THEME_WATCH":null});
}

function eeAppleTvItemsFromHtml_(html, storefront, term) {
  html=String(html||"");
  var subject=eeAppleTvSubject_(term);
  var items=[];
  var seen={};

  /*
   * First parse server-rendered search cards. Attribute order and the
   * distance between href and artwork are deliberately not assumed.
   */
  var cardPattern=/<a\b[^>]*data-testid=["']search-card-lockup["'][^>]*>[\s\S]*?<\/a>/gi;
  var card;

  while((card=cardPattern.exec(html))){
    var block=card[0];
    var opening=(block.match(/^<a\b[^>]*>/i)||[""])[0];

    var titleMatch=opening.match(/\baria-label=(["'])([\s\S]*?)\1/i);
    var hrefMatch=opening.match(/\bhref=(["'])([\s\S]*?)\1/i);

    if(!titleMatch||!hrefMatch)continue;

    var title=eeAppleTvHtmlDecode_(titleMatch[2]);
    var url=eeAppleTvHtmlDecode_(hrefMatch[2]);

    if(url.indexOf("/")===0)url="https://tv.apple.com"+url;
    if(!/^https:\/\/tv\.apple\.com\//i.test(url))continue;

    var idMatch=url.match(/\/(umc\.cmc\.[a-z0-9]+)(?:[/?#]|$)/i);
    if(!idMatch)continue;

    var srcsetMatch=block.match(/\bsrcset=(["'])([\s\S]*?)\1/i);
    var artwork="";

    if(srcsetMatch){
      artwork=eeAppleTvHtmlDecode_(srcsetMatch[2])
        .split(",")[0]
        .trim()
        .split(/\s+/)[0];
    }

    eeAppleTvPush_(items,seen,{
      id:idMatch[1],
      title:title,
      url:url,
      artworkUrl:artwork,
      mediaType:/\/show\//i.test(url)?"TV Show":"Film"
    },storefront,subject);
  }

  /*
   * Apple also keeps additional search results in embedded JSON. These
   * often are not rendered as <a> cards in the initial HTML, so the old
   * parser never saw them.
   */
  var marker='"$kind":"SearchCardComponent"';
  var offset=0;

  while(true){
    var start=html.indexOf(marker,offset);
    if(start<0)break;

    var next=html.indexOf(marker,start+marker.length);
    var end=next<0?Math.min(html.length,start+20000):Math.min(next,start+20000);
    var block=html.slice(start,end);

    var idMatch=block.match(/"id":"(umc\.cmc\.[a-z0-9]+)"/i);
    var titleMatch=block.match(/"title":"((?:\\.|[^"\\])*)"/);
    var typeMatch=block.match(/"type":"((?:\\.|[^"\\])*)"/);
    var artworkMatch=block.match(/"artwork":\{"template":"((?:\\.|[^"\\])*)"/);
    var descriptionMatch=block.match(/"description":"((?:\\.|[^"\\])*)"/);
    var castMatches=block.match(/"name":"((?:\\.|[^"\\])*)"/g)||[];

    if(idMatch&&titleMatch){
      var id=idMatch[1];
      var title=eeAppleTvJsonDecode_(titleMatch[1]);
      var mediaType=typeMatch?eeAppleTvJsonDecode_(typeMatch[1]):"Film";
      var artwork=artworkMatch?eeAppleTvJsonDecode_(artworkMatch[1]):"";

      if(artwork){
        artwork=artwork
          .replace(/\{w\}/g,"600")
          .replace(/\{h\}/g,"900")
          .replace(/\{f\}/g,"jpg");
      }

      var idPattern=id.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
      var urlPattern=new RegExp(
        "https:\\/\\/tv\\.apple\\.com\\/[^\"\\\\\\s]*"+idPattern,
        "i"
      );
      var urlMatch=block.match(urlPattern);

      if(!urlMatch){
        var globalStart=Math.max(0,start-3000);
        var globalEnd=Math.min(html.length,end+8000);
        urlMatch=html.slice(globalStart,globalEnd).match(urlPattern);
      }

      if(urlMatch){
        eeAppleTvPush_(items,seen,{
          id:id,
          title:title,
          url:eeAppleTvJsonDecode_(urlMatch[0]),
          artworkUrl:artwork,
          mediaType:/série|series|show/i.test(mediaType)?"TV Show":"Film",
          description:descriptionMatch?eeAppleTvJsonDecode_(descriptionMatch[1]):"",
          cast:castMatches.map(function(value){var match=value.match(/"name":"((?:\\.|[^"\\])*)"/);return match?eeAppleTvJsonDecode_(match[1]):"";}).filter(Boolean)
        },storefront,subject);
      }
    }

    offset=start+marker.length;
  }

  return items;
}

function eeAppleTvSearch_(term, storefront) {
  var url="https://tv.apple.com/"+String(storefront||"FR").toLowerCase()+"/search?term="+encodeURIComponent(term);
  var cache=CacheService.getScriptCache();
  var themeCacheSuffix=
    EE_APPLE_THEME_EXACT_TITLE
      ?"|theme:"+eeNorm_(EE_APPLE_THEME_EXACT_TITLE)
      :"|artist";
  var key="apple-tv:"+Utilities.base64EncodeWebSafe(
    Utilities.computeDigest(
      Utilities.DigestAlgorithm.SHA_256,
      url+themeCacheSuffix
    )
  ).slice(0,36);

  var cached=cache.get(key);
  if(cached)return JSON.parse(cached);

  var response=eeAppleFetch_(url,{muteHttpExceptions:true,headers:{"User-Agent":"Mozilla/5.0"}},"APPLE_TV_SEARCH");

  var items=eeAppleTvItemsFromHtml_(
    response.getContentText(),
    storefront,
    term
  );

  var text=JSON.stringify(items);
  if(text.length<95000)cache.put(key,text,21600);

  return items;
}

function eeFetchPosts_(startIndex, maxResults) {
  var url = EE_APPLE_CONFIG.feedUrl + "?alt=json&orderby=published&start-index=" + encodeURIComponent(startIndex) + "&max-results=" + encodeURIComponent(maxResults);
  var response = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
  if (response.getResponseCode() !== 200) throw new Error("Blogger feed returned " + response.getResponseCode());
  return ((JSON.parse(response.getContentText()).feed || {}).entry || []).map(function(entry){
    var alternate = (entry.link || []).filter(function(link){return link.rel === "alternate";})[0];
    return {id:String(entry.id.$t).split("post-").pop(),title:(entry.title||{}).$t||"",url:alternate?alternate.href:"",content:(entry.content||{}).$t||(entry.summary||{}).$t||"",labels:(entry.category||[]).map(function(category){return category.term;}),published:(entry.published||{}).$t||"",updated:(entry.updated||{}).$t||""};
  });
}


function eePayloadHasRecommendations_(payload) {
  return !!(payload&&Array.isArray(payload.categories)&&payload.categories.some(function(group){
    return group&&Array.isArray(group.items)&&group.items.length>0;
  }));
}

function eePayloadCategoryCounts_(payload) {
  var counts={};
  ((payload||{}).categories||[]).forEach(function(group){
    var category=String((group||{}).category||"");
    if(category)counts[category]=(counts[category]||0)+((group&&group.items)||[]).length;
  });
  return counts;
}

function eePayloadIdentityCorrection_(candidate,existing) {

  if(!eePayloadHasRecommendations_(candidate))return false;

  var candidateSubject=(candidate||{}).subject||{},
      existingSubject=(existing||{}).subject||{},
      candidateArtistNames=eeUnique_(
        candidateSubject.primaryArtists||[]
      ),
      existingArtistNames=eeUnique_(
        existingSubject.primaryArtists||[]
      ),
      candidateArtists=candidateArtistNames
        .map(eeNorm_)
        .sort(),
      existingArtists=existingArtistNames
        .map(eeNorm_)
        .sort(),
      primaryArtistsChanged=
        candidateArtists.join("|")!==
        existingArtists.join("|"),
      candidateTitle=String(candidateSubject.title||""),
      directMultiPrimaryCorrection=
        candidateArtistNames.length>1 &&
        primaryArtistsChanged &&
        candidateArtistNames.every(function(name){
          return eeExactEntityInText_(candidateTitle,name);
        });

  if(directMultiPrimaryCorrection)return true;

  var candidateIdentity=(candidate||{}).identity||{},
      existingIdentity=(existing||{}).identity||{},
      candidateId=String(candidateIdentity.artistId||""),
      existingId=String(existingIdentity.artistId||"");

  if(
    String(candidateIdentity.level||"")!=="HIGH" ||
    !candidateId
  )return false;

  var identityChanged=
        candidateId!==existingId;

  return identityChanged||primaryArtistsChanged;
}


function eePayloadQualityCorrection_(candidate,existing) {
  try{
    var registry=eeArtistRegistry_(),
        candidateIssues=eeReadyQualityIssues_(candidate,registry),
        existingIssues=eeReadyQualityIssues_(existing,registry);
    return !candidateIssues.length&&existingIssues.length>0;
  }catch(error){
    return false;
  }
}


    function eePayloadAtLeastAsUseful_(candidate,existing) {
      if(!eePayloadHasRecommendations_(candidate))return false;
      if(!eePayloadHasRecommendations_(existing))return true;
  if(String(candidate.postId||"")===String(existing.postId||"")&&
     eeReviewedThemePayload_(candidate)&&!eeReviewedThemePayload_(existing))return true;

      var candidateOwnership=Number(
            (((candidate||{}).diagnostics||{}).ownershipVersion)||0
          ),
          existingOwnership=Number(
            (((existing||{}).diagnostics||{}).ownershipVersion)||0
          );

      if(candidateOwnership>existingOwnership)return true;

      if(
        eePayloadIdentityCorrection_(candidate,existing)||
        eePayloadQualityCorrection_(candidate,existing)
      )return true;

      var next=eePayloadCategoryCounts_(candidate),
          prior=eePayloadCategoryCounts_(existing),
          nextItems={};

      ((candidate||{}).categories||[]).forEach(function(group){
        nextItems[group.category]=nextItems[group.category]||{};

        (group.items||[]).forEach(function(item){
          nextItems[group.category][String(
            item.stableId||
            item.url||
            item.title||
            ""
          )]=true;
        });
      });

      return Object.keys(prior).every(function(category){
        if(
          Number(next[category]||0)<
          Number(prior[category]||0)
        )return false;

        var available=nextItems[category]||{},
            priorGroup=((existing||{}).categories||[])
              .filter(function(group){
                return group.category===category;
              })[0]||{};

        return (priorGroup.items||[]).every(function(item){
          return !!available[String(
            item.stableId||
            item.url||
            item.title||
            ""
          )];
        });
      });
    }

function eePrimaryRecommendationRank_(item,primaryArtists,primaryArtistIds) {
  var itemId=String((item||{}).appleArtistId||""),creator=eeNorm_((item||{}).creator||"");
  if(itemId&&(primaryArtistIds||[]).map(String).indexOf(itemId)!==-1)return 0;
  if((primaryArtists||[]).some(function(name){return creator===eeNorm_(name);}))return 0;
  return 1;
}

function eeStoredPayloadHasRecommendations_(stored) {
  var value=String(stored||"");
  if(!value)return false;
  try{return eePayloadHasRecommendations_(eeDecodePayloadCell_(value));}catch(error){return false;}
}

function eeReviewedPostSubjects_(postId) {
  try{var override=(eeArtistRegistry_().articleOverrides||{})[String(postId||"")]||{};return override.primaryArtists||[];}catch(error){return [];}
}

function eeEmptyClassification_(diagnostics) {
  diagnostics=diagnostics||{};
  if(!diagnostics.primaryArtists||!diagnostics.primaryArtists.length)return "EMPTY_NO_SUBJECT";
  if(!diagnostics.identity||diagnostics.identity.level!=="HIGH")return "EMPTY_IDENTITY_LOW";
  if(!Number(diagnostics.rawResultCount||0))return "EMPTY_NO_RAW_RESULTS";
  if(Number(diagnostics.acceptedCount||0)===0&&Number(diagnostics.rejectedCount||0)>0)return "EMPTY_ALL_CANDIDATES_REJECTED";
  if(Number(diagnostics.relationshipRejectedCount||0)>0)return "EMPTY_NO_QUALIFYING_RELATIONSHIP";
  return "EMPTY_OTHER";
}

function eePublicPayload_(payload) {
  if(!payload)return null;
  var copy=JSON.parse(JSON.stringify(payload));
  delete copy.diagnostics;
  return copy;
}


function eeProcessPost_(post, retryCount) {

  if (!eeAppleSettings_().enabled) {
    return {
      schemaVersion: 1,
      postId: String(post.id),
      categories: []
    };
  }

  try {

    var payload = eeGeneratePayload_(post);
    var hasRecommendations=eePayloadHasRecommendations_(payload);

    var writeAccepted;
    if (hasRecommendations) {
      writeAccepted=eePutPayload_(post, payload, "READY", "", retryCount);
    } else {
      writeAccepted=eePutPayload_(post, payload, "EMPTY", String((payload.diagnostics||{}).emptyClassification||"EMPTY_OTHER"), retryCount);
    }

    if(writeAccepted===false){
      var retained=eeGetPayload_(post.id);
      if(eePayloadHasRecommendations_(retained))return retained;
    }
    return payload;

  } catch(error) {

    if (error && (error.retryable || eeEnrichmentTransient_(error))) throw error;

    try {
      eePutPayload_(
        post,
        {
          schemaVersion: 1,
          postId: String(post.id),
          categories: []
        },
        "ERROR",
        String(error && error.message || error),
        retryCount
      );
    } catch(storeError) {}

    throw error;

  }

}

function eeBackfillBatch(silent) {
  var settings = eeAppleSettings_();

  if (!settings.enabled) {
    var disabledResult = {status:"DISABLED"};
    console.log(JSON.stringify(disabledResult, null, 2));
    return disabledResult;
  }

  var properties = PropertiesService.getScriptProperties();
  var start = Math.max(1, Number(properties.getProperty("EE_APPLE_BACKFILL_INDEX") || 1));
  var posts = eeFetchPosts_(start, EE_APPLE_CONFIG.backfillBatchSize);

  if (!posts.length) {
    var completeResult = {
      status:"COMPLETE",
      processed:0,
      nextIndex:start,
      results:[]
    };

    if (!silent) console.log(JSON.stringify(completeResult, null, 2));
    return completeResult;
  }

  properties.setProperty("EE_APPLE_BACKFILL_COMPLETE", "false");
  var retryLater=null;
  var results = [];

  posts.forEach(function(post) {
    try {
      var existing = eeGetPayload_(post.id);

      if (eePayloadHasRecommendations_(existing)) {
        results.push({
          postId:String(post.id),
          title:post.title,
          status:"SKIPPED_READY"
        });
        return;
      }

      var payload = eeProcessPost_(post);
      var counts = {};

      (payload.categories || []).forEach(function(group) {
        counts[String(group.category || "")] =
          Array.isArray(group.items) ? group.items.length : 0;
      });

      var hasRecommendations = Object.keys(counts).some(function(category) {
  return counts[category] > 0;
});

results.push({
  postId:String(post.id),
  title:post.title,
  status:hasRecommendations ? "READY" : "EMPTY",
  categoryCounts:counts
});

    } catch(error) {
      if(error&&error.retryable)retryLater={postId:String(post.id),status:"RETRY_LATER",error:String(error.code||error.message||error)};
      else results.push({postId:String(post.id),title:post.title,status:"ERROR",error:String(error&&error.message||error)});
    }
  });

  if(retryLater)return {status:"RETRY_LATER",startIndex:start,fetched:posts.length,nextIndex:start,results:results.concat([retryLater])};
  var next = start + posts.length;
  properties.setProperty("EE_APPLE_BACKFILL_INDEX", String(next));

  var result = {
    status:"OK",
    startIndex:start,
    fetched:posts.length,
    nextIndex:next,
    results:results
  };

  if (!silent) console.log(JSON.stringify(result, null, 2));

  return result;
}

function eeProcessNewestPosts() {
  if (!eeAppleSettings_().enabled) return {status:"DISABLED"};

  var posts = eeFetchPosts_(1, 10);
  var results = [];

  posts.forEach(function(post) {
    try {
      var existingNewest = eeGetPayload_(post.id);

      if (eePayloadHasRecommendations_(existingNewest)) {
        results.push({postId:String(post.id),status:"SKIPPED_READY"});
        return;
      }

      var payload=eeProcessPost_(post);
      results.push({postId:String(post.id),status:eePayloadHasRecommendations_(payload)?"READY":"EMPTY",categories:(payload.categories||[]).map(function(group){return [group.category,group.items.length];})});
    } catch(error) {
      results.push({
        postId:String(post.id),
        status:"ERROR",
        error:String(error && error.message || error)
      });
    }
  });

  return {status:"OK",results:results};
}

function eeTitleRoleRelationship_(post) {
  var raw=String(post.title||"").trim();
  var title=raw
    .replace(/^\s*(?:album|record|concert|live)\s+review\s*:\s*/i,"")
    .replace(/^\s*(?:r\.?i\.?p\.?|interview)\s*:?\s*/i,"");

  var match=title.match(/^(.{1,80}?),\s*(?:drummer|guitarist|bassist|bass player|singer|vocalist|frontman|keyboardist|pianist|organist|multi-instrumentalist|saxophonist|trumpeter|violinist|producer|songwriter|member)\s+(?:of|for|with|in)\s+(.+?)\s*$/i);
  if(!match)return null;

  var person=String(match[1]||"").trim();
  var artist=String(match[2]||"").replace(/[.!?]+$/,"").trim();

  if(!person||!artist||eeNorm_(person)===eeNorm_(artist))return null;
  return {person:person,artist:artist,source:"title role relationship"};
}

function eeEntitySignalCandidates_(post) {
  var generic=/^(?:news|review|album review|record review|concert review|live review|interview|obituary|r\.?i\.?p\.?|music|rock|hard rock|classic rock|alternative rock|indie rock|progressive rock|prog|blues|blues rock|metal|heavy metal|death metal|black metal|thrash metal|doom metal|country|folk|americana|pop|punk|punk rock|hardcore|jazz|electronic|electronica|hip[- ]?hop|rap|r&b|soul|funk|reggae|ska|festival|tour|video|new|dates?|releases?|announces?|paris|album|single|song|track|show|tickets?|playlist|friday'?s playlist)$/i;

  var values=[],
      rawTitle=String(post.title||"").trim(),
      title=rawTitle
        .replace(/^\s*(?:album|record|concert|live)\s+review\s*:\s*/i,"")
        .replace(/^\s*(?:r\.?i\.?p\.?|interview)\s*:?\s*/i,""),
      titleLead=title.split(/\s+[–—]\s+/)[0].trim(),
      body=String(post.content||"")
        .replace(/<[^>]+>/g," ")
        .replace(/&nbsp;|&#160;/gi," "),
      bodyNorm=eeNorm_(body);

  var role=eeTitleRoleRelationship_(post);

  if(role){
    values.push({
      name:role.artist,
      strength:110,
      source:"title role primary artist"
    });
    values.push({
      name:role.person,
      strength:105,
      source:"title role article subject"
    });
  }

  var concertMatch=title.match(/^(.+?)\s+@\s+.+?(?:\s+-\s+.+)?$/);
  var concertSubject=concertMatch?String(concertMatch[1]||"").trim():"";

  var editorialMatch=title.match(
    /^(?:watch|hear|listen to|stream|see|check out|premiere)\s+(.{1,80}?)(?=[’'](?:s\b|\s)|\s+(?:performs?|performing|plays?|playing|covers?|covering|releases?|releasing|shares?|sharing|announces?|announcing|returns?|returning|debuts?|debuting|unveils?|unveiling|drops?|dropping|presents?|presenting)\b)/i
  );

  var editorialSubject=editorialMatch
    ? String(editorialMatch[1]||"").replace(/[.!?:;,]+$/,"").trim()
    : "";

  if(
    editorialSubject &&
    !generic.test(editorialSubject) &&
    eeNorm_(editorialSubject).split(" ").length<=7
  ){
    values.push({
      name:editorialSubject,
      strength:102,
      source:"editorial action title subject"
    });
  }

  if(concertSubject){
    if(
      !generic.test(concertSubject) &&
      eeNorm_(concertSubject).split(" ").length<=7
    ){
      values.push({
        name:concertSubject,
        strength:100,
        source:"concert title subject"
      });
    }
  }else{
    var separator=title.match(/\s+[–—-]\s+|\s*:\s+|\s*,\s*/);
    if(separator){
      var subject=title.slice(0,separator.index).trim();
      if(
        subject &&
        !generic.test(subject) &&
        eeNorm_(subject).split(" ").length<=7
      ){
        values.push({
          name:subject,
          strength:100,
          source:"title structure"
        });
      }
    }
  }

  /*
   * Labels are valuable even when the article title is not artist-led.
   * Genre/structural labels stay excluded from artist identity.
   *
   * A label occurring in the body is substantially stronger than a naked
   * label because it establishes that the entity is actually discussed.
   */
  (post.labels||[]).forEach(function(label){
    var text=String(label||"").trim(),
        normalized=eeNorm_(text),
        words=normalized.split(" ").filter(Boolean);

    if(!text||generic.test(text)||!words.length||words.length>7)return;

    var mentions=normalized
      ? bodyNorm.split(normalized).length-1
      : 0;

    if(concertSubject&&normalized===eeNorm_(concertSubject)){
      values.push({
        name:text,
        strength:96,
        source:"concert-title-corroborated label"
      });
    }else if(eeContains_(titleLead,text)){
      values.push({
        name:text,
        strength:96,
        source:"title-corroborated label"
      });
    }else if(mentions>=2){
      values.push({
        name:text,
        strength:95,
        source:"body-corroborated artist label"
      });
    }else if(mentions===1){
      values.push({
        name:text,
        strength:90,
        source:"body-supported artist label"
      });
    }
  });

  var seen={};

  return values.filter(function(value){
    var key=eeNorm_(value.name);
    if(!key||seen[key])return false;
    seen[key]=true;
    return true;
  }).sort(function(a,b){
    return b.strength-a.strength||
      eeNorm_(a.name).localeCompare(eeNorm_(b.name));
  }).slice(0,6);
}

function eeAppleLabelFallbackArtists_(post) {
  var generic=/^(?:news|review|album review|record review|concert|concert review|live report|live review|interview|obituary|r\.?i\.?p\.?|music|rock|hard rock|classic rock|alternative rock|indie rock|progressive rock|prog|blues|blues rock|metal|heavy metal|country|folk|americana|pop|punk|jazz|electronic|festival|tour|video|new|dates?|releases?|announces?|paris|album|single|song|track|show|tickets?|photos?|playlist|friday'?s playlist)$/i;
  var body=eeNorm_(String(post.content||"").replace(/<[^>]+>/g," ").replace(/&nbsp;|&#160;/gi," "));
  var storefront=eeAppleSettings_().storefront;

  var candidates=(post.labels||[]).map(function(label){
    var name=String(label||"").trim();
    var normalized=eeNorm_(name);
    var words=normalized.split(" ").filter(Boolean);
    var mentions=normalized?body.split(normalized).length-1:0;
    return {name:name,normalized:normalized,words:words.length,mentions:mentions};
  }).filter(function(candidate){
    return candidate.name&&!generic.test(candidate.name)&&candidate.words>=2&&candidate.mentions>=2;
  }).sort(function(a,b){
    return b.mentions-a.mentions||a.normalized.localeCompare(b.normalized);
  }).slice(0,8);

  var validated=[];

  candidates.forEach(function(candidate){
    var response=eeAppleSearch_({
      term:candidate.name,
      storefront:storefront,
      media:"music",
      entity:"album"
    });

    var exact=(response.results||[]).filter(function(raw){
      return eeNorm_(raw.artistName||"")===candidate.normalized;
    });

    var uniqueAlbums={};
    exact.forEach(function(raw){
      var id=String(raw.collectionId||"");
      var title=eeNorm_(raw.collectionName||"");
      if(id||title)uniqueAlbums[id+"|"+title]=true;
    });

    if(Object.keys(uniqueAlbums).length>=3)validated.push(candidate.name);
  });

  return validated.length>=2?eeUnique_(validated):[];
}

function eePublicEntityJson_(url) {
  var key="ee-entity:"+Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256,url)).slice(0,36);
  var cache=CacheService.getScriptCache();
  var cached=cache.get(key);
  if(cached)return JSON.parse(cached);

  var lock=LockService.getScriptLock();
  lock.waitLock(30000);

  try {
    cached=cache.get(key);
    if(cached)return JSON.parse(cached);

    var properties=PropertiesService.getScriptProperties();
    var retryable={429:true,500:true,502:true,503:true,504:true};
    var attempts=3;
    var lastError=null;

    for(var attempt=0;attempt<attempts;attempt+=1){
      var readOnly=typeof EE_APPLE_READ_ONLY_GENERATION!=="undefined"&&EE_APPLE_READ_ONLY_GENERATION;
      var last=Number(properties.getProperty("EE_ENTITY_LAST_REQUEST_AT")||0);
      if(readOnly&&typeof EE_APPLE_READ_ONLY_ENTITY_LAST_REQUEST_AT!=="undefined"){
        last=Math.max(last,Number(EE_APPLE_READ_ONLY_ENTITY_LAST_REQUEST_AT||0));
      }
      var wait=Math.max(0,1100-(Date.now()-last));
      if(wait)Utilities.sleep(wait);

      try {
        var response=UrlFetchApp.fetch(url,{
          muteHttpExceptions:true,
          headers:{
            Accept:"application/json",
            "User-Agent":"ElectricEyeRelatedApple/1.0 (https://www.electriceyerock.com/)"
          }
        });

        if(readOnly&&typeof EE_APPLE_READ_ONLY_ENTITY_LAST_REQUEST_AT!=="undefined"){
          EE_APPLE_READ_ONLY_ENTITY_LAST_REQUEST_AT=Date.now();
        }else{
          properties.setProperty("EE_ENTITY_LAST_REQUEST_AT",String(Date.now()));
        }

        var code=response.getResponseCode();

        if(code===200){
          var value=JSON.parse(response.getContentText());
          var text=JSON.stringify(value);
          if(text.length<95000)cache.put(key,text,21600);
          return value;
        }

        lastError=new Error("MusicBrainz returned "+code);

        if(!retryable[code]){
          throw lastError;
        }

      } catch(error) {
        lastError=error;
      }

      if(attempt<attempts-1){
        Utilities.sleep(1500*Math.pow(2,attempt));
      }
    }

    throw lastError||new Error("MusicBrainz request failed");

  } finally {
    lock.releaseLock();
  }
}
function eeAppleStrongTitleProfile_(signal) {
  if(Number(signal.strength||0)<100)return null;

  var response=eeAppleSearch_({
    term:signal.name,
    storefront:eeAppleSettings_().storefront,
    media:"music",
    entity:"album"
  });

  var needle=eeNorm_(signal.name),byArtist={};

  (response.results||[]).forEach(function(raw){
    if(eeNorm_(raw.artistName||"")!==needle)return;

    var artistId=String(raw.artistId||"");
    if(!artistId)return;

    if(!byArtist[artistId]){
      byArtist[artistId]={
        artistId:artistId,
        name:String(raw.artistName||signal.name),
        albums:{}
      };
    }

    var albumKey=String(raw.collectionId||"")+"|"+eeNorm_(raw.collectionName||"");
    if(albumKey!=="|")byArtist[artistId].albums[albumKey]=true;
  });

  var candidates=Object.keys(byArtist).map(function(key){
    var candidate=byArtist[key];
    candidate.albumCount=Object.keys(candidate.albums).length;
    return candidate;
  }).filter(function(candidate){
    return candidate.albumCount>=3;
  });

  if(candidates.length!==1)return null;

  var chosen=candidates[0];

  return {
    name:chosen.name,
    aliases:eeUnique_([signal.name,chosen.name]),
    priority:Number(signal.strength||100),
    appleArtistId:chosen.artistId,
    confidence:"HIGH",
    evidence:[
      signal.source+" exact Apple catalogue match",
      String(chosen.albumCount)+" exact-name album results"
    ],
    primaryArtists:[chosen.name],
    people:[],
    members:[],
    collaborators:[],
    producers:[],
    sideProjects:[],
    relatedArtists:[]
  };
}

function eeMusicBrainzAppleArtistId_(relations) {
  var ids=[];

  (relations||[]).forEach(function(relation){
    if(
      relation["target-type"]!=="url" ||
      !relation.url ||
      !relation.url.resource
    )return;

    var target=String(relation.url.resource||"");
    var match=target.match(
      /music\.apple\.com\/[^/]+\/artist\/(?:[^/]+\/)?(\d+)/i
    );

    if(match)ids.push(String(match[1]));
  });

  ids=eeUnique_(ids);
  return ids.length===1?ids[0]:"";
}

function eeMusicBrainzResolve_(signal,post) {
  var search=eePublicEntityJson_(
    "https://musicbrainz.org/ws/2/artist/?query=artist:%22"+
    encodeURIComponent(signal.name)+
    "%22&limit=8&fmt=json"
  );

  var needle=eeNorm_(signal.name);

  var exact=(search.artists||[]).filter(function(artist){
    var names=[artist.name].concat(
      (artist.aliases||[]).map(function(alias){
        return alias.name;
      })
    );

    return Number(artist.score||0)>=95 &&
      names.some(function(name){
        return eeNorm_(name)===needle;
      });
  }).slice(0,5);

  if(!exact.length)return null;

  var articleText=[
    String((post||{}).title||""),
    String((post||{}).content||"").replace(/<[^>]+>/g," "),
    ((post||{}).labels||[]).join(" ")
  ].join(" ");

  var candidates=[];

  exact.forEach(function(artist){
    var detail=eePublicEntityJson_(
      "https://musicbrainz.org/ws/2/artist/"+
      encodeURIComponent(artist.id)+
      "?inc=artist-rels+url-rels&fmt=json"
    );

    var relationNames=[];

    (detail.relations||[]).forEach(function(relation){
      if(
        relation["target-type"]==="artist" &&
        relation.artist &&
        relation.artist.name
      ){
        relationNames.push(String(relation.artist.name));
      }
    });

    relationNames=eeUnique_(relationNames);

    var relationshipHits=relationNames.filter(function(name){
      return eeContains_(articleText,name);
    });

    candidates.push({
      artist:artist,
      detail:detail,
      relationshipNames:relationNames,
      relationshipHits:relationshipHits,
      relationshipHitCount:relationshipHits.length,
      searchScore:Number(artist.score||0),
      appleArtistId:eeMusicBrainzAppleArtistId_(detail.relations||[])
    });
  });

  candidates.sort(function(a,b){
    return b.relationshipHitCount-a.relationshipHitCount ||
      b.searchScore-a.searchScore ||
      String(a.artist.id).localeCompare(String(b.artist.id));
  });

  var chosen=null,
      contextDisambiguated=false;

  if(candidates.length===1){
    chosen=candidates[0];
  }else{
    var top=candidates[0],
        second=candidates[1];

    /*
     * Same-name artists require contextual evidence.
     *
     * Example:
     * Wargasm (US) and WARGASM (UK) both match the name, but an article
     * mentioning Sam Matlock and Milkie Way uniquely selects the UK act.
     */
    if(
      top.relationshipHitCount>=1 &&
      top.relationshipHitCount>second.relationshipHitCount
    ){
      chosen=top;
      contextDisambiguated=true;
    }
  }

  if(!chosen)return null;

  var artist=chosen.artist,
      detail=chosen.detail,
      profile={
        profileResolverVersion:2,
        name:artist.name,
        aliases:eeUnique_(
          [signal.name].concat(
            (artist.aliases||[]).map(function(alias){
              return alias.name;
            })
          )
        ),
        priority:Number(artist.score||0),
        musicBrainzId:artist.id,
        appleArtistId:chosen.appleArtistId||"",
        confidence:"HIGH",
        evidence:[
          signal.source+" exact match",
          "MusicBrainz score "+String(artist.score)
        ],
        primaryArtists:[artist.name],
        people:artist.type==="Person"?[artist.name]:[],
        members:[],
        collaborators:[],
        producers:[],
        sideProjects:[],
        relatedArtists:[],
        country:String(detail.country||artist.country||""),
        artistType:String(detail.type||artist.type||""),
        disambiguation:String(
          detail.disambiguation||artist.disambiguation||""
        ),
        lifeSpan:detail["life-span"]||artist["life-span"]||{},
        sameNameCandidateCount:candidates.length,
        contextDisambiguated:contextDisambiguated,
        disambiguationEvidenceNames:chosen.relationshipHits.slice()
      };

  if(chosen.relationshipHits.length){
    profile.evidence.push(
      "article relationship evidence: "+
      chosen.relationshipHits.join(", ")
    );
  }

  (detail.relations||[]).forEach(function(relation){
    if(
      relation["target-type"]!=="artist" ||
      !relation.artist ||
      !relation.artist.name
    )return;

    var name=relation.artist.name,
        type=String(relation.type||"").toLowerCase();

    if(type==="member of band"){
      if(artist.type==="Group")profile.members.push(name);
      else profile.sideProjects.push(name);
    }else if(
      type==="collaboration" ||
      type==="supporting musician"
    ){
      profile.collaborators.push(name);
    }else if(
      type==="producer" ||
      type==="producer position"
    ){
      profile.producers.push(name);
    }else if(
      type==="subgroup" ||
      type==="tribute"
    ){
      profile.relatedArtists.push(name);
    }
  });

  [
    "members",
    "collaborators",
    "producers",
    "sideProjects",
    "relatedArtists"
  ].forEach(function(key){
    profile[key]=eeUnique_(profile[key]).slice(0,12);
  });

  return profile;
}

function eeSaveEntityProfile_(profile) {if(typeof EE_APPLE_READ_ONLY_GENERATION!=="undefined"&&EE_APPLE_READ_ONLY_GENERATION)return profile;
  var profiles=eeEntityProfiles_().filter(function(value){
    return String(value.musicBrainzId||"")!==
      String(profile.musicBrainzId||"");
  });

  profiles.unshift(profile);
  profiles=profiles.slice(0,30);

  var properties=PropertiesService.getScriptProperties(),
      text=JSON.stringify(profiles);

  while(text.length>8500&&profiles.length>1){
    profiles.pop();
    text=JSON.stringify(profiles);
  }

  properties.setProperty("EE_APPLE_ENTITY_PROFILES",text);
  return profile;
}

function eeCachedEntityProfile_(post) {
  var signals=eeEntitySignalCandidates_(post),
      profiles=eeEntityProfiles_(),
      articleText=[
        String(post.title||""),
        String(post.content||"").replace(/<[^>]+>/g," "),
        (post.labels||[]).join(" ")
      ].join(" ");

  for(var signalIndex=0;signalIndex<signals.length;signalIndex+=1){
    var needle=eeNorm_(signals[signalIndex].name);

    var matched=profiles.filter(function(profile){
      if(Number(profile.profileResolverVersion||0)<2)return false;

      return eeUnique_(
        [profile.name].concat(profile.aliases||[])
      ).some(function(alias){
        return eeNorm_(alias)===needle;
      });
    }).filter(function(profile){
      if(!profile.contextDisambiguated)return true;

      var evidence=profile.disambiguationEvidenceNames||[];

      return evidence.some(function(name){
        return eeContains_(articleText,name);
      });
    });

    if(matched.length===1)return matched[0];
  }

  return null;
}

function eeAcquireEntityProfile_(post) {
  var signals=eeEntitySignalCandidates_(post);
  var lastError=null;

  for(var index=0;index<signals.length;index+=1){
    var profile=null;

    try {
      profile=eeMusicBrainzResolve_(signals[index],post);
      if(profile)return eeSaveEntityProfile_(profile);
    } catch(error) {
      lastError=error;
    }

    try {
      profile=eeAppleStrongTitleProfile_(signals[index]);
      if(profile)return profile;
    } catch(appleError) {
      if(!lastError)lastError=appleError;
    }
  }

  if(lastError)throw lastError;
  return null;
}

function eeIdentityMappings_() {
  try { return JSON.parse(PropertiesService.getScriptProperties().getProperty("EE_APPLE_IDENTITY_MAPPINGS") || "[]"); } catch(error) { return []; }
}
function eeSaveIdentityMapping_(record) {if(typeof EE_APPLE_READ_ONLY_GENERATION!=="undefined"&&EE_APPLE_READ_ONLY_GENERATION)return record;
  var records=eeIdentityMappings_().filter(function(value){return !(eeNorm_(value.alias)===eeNorm_(record.alias)&&String(value.artistId)===String(record.artistId));});
  records.push(record);PropertiesService.getScriptProperties().setProperty("EE_APPLE_IDENTITY_MAPPINGS",JSON.stringify(records));return record;
}
function eeResolveIdentity_(analysis, musicResults) {
  var subject=eeNorm_(analysis.primaryArtists[0]||""), existingId=String((analysis.existingAppleArtistIds||[])[0]||""), mappings=eeIdentityMappings_(), scores={};
  (musicResults||[]).forEach(function(raw){var id=String(raw.artistId||""),name=eeNorm_(raw.artistName),key=id;if(!id)return;if(!scores[key])scores[key]={artistId:id,score:0,releases:0,exactName:false};if(name===subject&&!scores[key].exactName){scores[key].exactName=true;scores[key].score+=30;}scores[key].releases+=1;});
  mappings.forEach(function(mapping){if(eeNorm_(mapping.alias)!==subject)return;if(mapping.status==="REJECTED")delete scores[String(mapping.artistId)];else if(scores[String(mapping.artistId)])scores[String(mapping.artistId)].score+=70;});
  var approvedIds=eeUnique_(mappings.filter(function(mapping){
    return eeNorm_(mapping.alias)===subject &&
      (mapping.status==="APPROVED" || mapping.status==="VERIFIED");
  }).map(function(mapping){
    return String(mapping.artistId||"");
  }).filter(Boolean));

  if(approvedIds.length===1){
    if(scores[approvedIds[0]]){
      return {
        level:"HIGH",
        artistId:approvedIds[0],
        confidenceScore:100,
        decisionReason:"TRUSTED_IDENTITY_MAPPING"
      };
    }
    return {
      level:"MODERATE",
      artistId:null,
      confidenceScore:50,
      decisionReason:"APPROVED_IDENTITY_NOT_CONFIRMED",
      hardAmbiguity:true
    };
  }

  if(approvedIds.length>1){
    return {
      level:"MODERATE",
      artistId:null,
      confidenceScore:55,
      decisionReason:"MULTIPLE_TRUSTED_IDENTITY_MAPPINGS",
      hardAmbiguity:true
    };
  }
  if(existingId&&scores[existingId])scores[existingId].score+=70;
  var exactKeys=Object.keys(scores).filter(function(key){
    return scores[key].exactName;
  });

  var rankedExact=exactKeys.slice().sort(function(a,b){
    return scores[b].releases-scores[a].releases||
      String(a).localeCompare(String(b));
  });

  var dominantExactId=null;

  if(rankedExact.length>1){
    var topExactReleases=scores[rankedExact[0]].releases;
    var secondExactReleases=scores[rankedExact[1]].releases;

    if(
      topExactReleases>=6 &&
      topExactReleases>=secondExactReleases*2 &&
      topExactReleases-secondExactReleases>=4
    ){
      dominantExactId=rankedExact[0];
    }
  }

  Object.keys(scores).forEach(function(key){
    if(scores[key].releases<3)return;

    if(
      scores[key].exactName &&
      (exactKeys.length===1||key===dominantExactId)
    ){
      scores[key].score+=45;
    }else{
      scores[key].score+=18;
    }
  });
  var ranked=Object.keys(scores).map(function(key){return scores[key];}).sort(function(a,b){return b.score-a.score;});var best=ranked[0];
  if(!best||best.score<70||(ranked[1]&&best.score-ranked[1].score<15))return {level:best&&best.score>=45?"MODERATE":"LOW",artistId:null,confidenceScore:best?best.score:0};
  return {level:"HIGH",artistId:best.artistId,confidenceScore:best.score};
}

function eePayloadSheet_() {
  var settings = eeAppleSettings_();
  if (!settings.spreadsheetId) throw new Error("EE_APPLE_SPREADSHEET_ID is not configured");
  var spreadsheet = SpreadsheetApp.openById(settings.spreadsheetId);
  var sheet = spreadsheet.getSheetByName("Apple Payloads") || spreadsheet.insertSheet("Apple Payloads");
  if (sheet.getLastRow() === 0) sheet.appendRow(["postId", "canonicalUrl", "generatedAt", "storefront", "payloadJson", "status", "error", "retryCount"]);
  else if (sheet.getLastColumn() < 8) sheet.getRange(1, 8).setValue("retryCount");
  // Blogger post IDs can exceed the safe integer range used by Sheets.
  // Keep column A as plain text so 19-digit IDs are never rounded.
  sheet.getRange("A:A").setNumberFormat("@");

  return sheet;
}

function eeEncodePayloadCell_(payload) {
  var json = JSON.stringify(payload);
  if (json.length <= 45000) return json;

  var gzip = Utilities.gzip(
    Utilities.newBlob(json, "application/json", "payload.json")
  );
  var encoded = "GZIP64:" + Utilities.base64Encode(gzip.getBytes());

  if (encoded.length > 49000) {
    throw new Error(
      "Encoded payload still exceeds safe Google Sheets cell size: " +
      encoded.length + " characters"
    );
  }

  return encoded;
}

function eeDecodePayloadCell_(value) {
  var stored = String(value || "");
  if (!stored) return null;

  if (stored.indexOf("GZIP64:") === 0) {
    var bytes = Utilities.base64Decode(stored.slice(7));
    var gzipBlob = Utilities.newBlob(bytes, "application/gzip", "payload.json.gz");
    var json = Utilities.ungzip(gzipBlob).getDataAsString("UTF-8");
    return JSON.parse(json);
  }

  return JSON.parse(stored);
}


function eePayloadRowRecord_(row,rowNumber) {
  row=row||[];
  var stored=String(row[4]||""),status=String(row[5]||""),payload=null;
  try{if(stored)payload=eeDecodePayloadCell_(stored);}catch(error){payload=null;}
  var timestamp=row[2] instanceof Date?row[2].getTime():Date.parse(String(row[2]||""));
  timestamp=Number.isFinite(timestamp)?timestamp:-1;
  return {postId:String(row[0]||""),rowNumber:Number(rowNumber||0),row:row,status:status,payload:payload,validReady:status==="READY"&&eePayloadHasRecommendations_(payload),timestamp:timestamp};
}

function eePayloadRowPreferred_(candidate,current) {
  if(!candidate)return false;
  if(!current)return true;
  if(candidate.validReady!==current.validReady)return candidate.validReady;
  if(candidate.timestamp!==current.timestamp)return candidate.timestamp>current.timestamp;
  return candidate.rowNumber>current.rowNumber;
}

function eeCanonicalPayloadRowFromValues_(values,postId) {
  postId=String(postId||"");
  var best=null;
  for(var row=1;row<(values||[]).length;row+=1){
    if(String(values[row][0])!==postId)continue;
    var candidate=eePayloadRowRecord_(values[row],row+1);
    if(eePayloadRowPreferred_(candidate,best))best=candidate;
  }
  return best;
}

function eeGetPayload_(postId) {
  postId=String(postId||"");
  if(!/^[0-9]+$/.test(postId))return null;

  var cache=null,
      cacheKey="ee-payload-full-v1:"+postId,
      cached=null;

  try{
    if(typeof CacheService!=="undefined"){
      cache=CacheService.getScriptCache();
      cached=cache.get(cacheKey);
    }
  }catch(cacheReadError){
    cache=null;
    cached=null;
  }

  if(cached){
    try{
      var cachedPayload=JSON.parse(cached);
      if(eePayloadHasRecommendations_(cachedPayload)){
        return cachedPayload;
      }
    }catch(cacheParseError){}
  }

  var sheet=eePayloadSheet_(),lastRow=sheet.getLastRow();
  if(lastRow<2)return null;

  var matches=sheet.getRange(2,1,lastRow-1,1)
        .createTextFinder(postId)
        .matchEntireCell(true)
        .findAll(),
      best=null;

  (matches||[]).forEach(function(match){
    var rowNumber=match.getRow(),
        row=sheet.getRange(rowNumber,1,1,8).getValues()[0];

    if(String(row[0])!==postId)return;

    var candidate=eePayloadRowRecord_(row,rowNumber);
    if(eePayloadRowPreferred_(candidate,best))best=candidate;
  });

  var payload=best&&best.validReady?best.payload:null;

  if(payload&&cache){
    try{
      var text=JSON.stringify(payload);
      if(text.length<90000){
        cache.put(
          cacheKey,
          text,
          EE_APPLE_CONFIG.payloadCacheSeconds
        );
      }
    }catch(cacheWriteError){}
  }

  return payload;
}

function eePublicPayloadPage_(payload,category,offset,limit) {
  if(!eePayloadHasRecommendations_(payload))return null;
  category=String(category||"").toUpperCase();
  var allowed={LISTEN:true,WATCH:true,READ:true};
  var parsedOffset=Number(offset),parsedLimit=Number(limit);
  parsedOffset=Number.isFinite(parsedOffset)&&parsedOffset>=0?Math.floor(parsedOffset):0;
  parsedLimit=Number.isFinite(parsedLimit)&&parsedLimit>0?Math.min(4,Math.floor(parsedLimit)):4;
  if(category&&!allowed[category])return null;
  var result={},groups=[];
  ["schemaVersion","generationVersion","postId","title","url","storefront","generatedAt","subject","identity"].forEach(function(key){if(Object.prototype.hasOwnProperty.call(payload,key))result[key]=payload[key];});
  (payload.categories||[]).forEach(function(group){
    var name=String(group.category||"").toUpperCase();if(!allowed[name]||(category&&name!==category))return;
    var items=Array.isArray(group.items)?group.items:[],start=category?parsedOffset:0,page=items.slice(start,start+parsedLimit),total=items.length;
    if(!category&&!page.length)return;
    groups.push({category:name,items:page,total:total,offset:start,limit:parsedLimit,hasMore:start+page.length<total,nextOffset:Math.min(total,start+page.length)});
  });
  result.categories=groups;return result;
}

function eeClearPublicPayloadCache_(postId,previousPayload,nextPayload) {
  var cache=CacheService.getScriptCache(),
      lengths={LISTEN:0,WATCH:0,READ:0},
      keys=["ee-public-v3:"+[String(postId),"ALL","0","4"].join(":")];

  [previousPayload,nextPayload].forEach(function(payload){
    ((payload||{}).categories||[]).forEach(function(group){
      var category=String(group.category||"").toUpperCase();

      if(!Object.prototype.hasOwnProperty.call(lengths,category))return;

      lengths[category]=Math.max(
        lengths[category],
        Array.isArray(group.items)?group.items.length:0
      );
    });
  });

  Object.keys(lengths).forEach(function(category){
    for(var offset=0;offset<lengths[category];offset+=4){
      keys.push(
        "ee-public-v3:"+
        [String(postId),category,String(offset),"4"].join(":")
      );
    }
  });

  if(cache.removeAll){
    for(var start=0;start<keys.length;start+=100){
      cache.removeAll(keys.slice(start,start+100));
    }
  }else{
    keys.forEach(function(key){cache.remove(key);});
  }

  var fullKey="ee-payload-full-v1:"+String(postId);

  try{cache.remove(fullKey);}catch(fullCacheRemoveError){}

  if(eePayloadHasRecommendations_(nextPayload)){
    try{
      var fullText=JSON.stringify(nextPayload);

      if(fullText.length<90000){
        cache.put(
          fullKey,
          fullText,
          EE_APPLE_CONFIG.payloadCacheSeconds
        );
      }
    }catch(fullCacheWriteError){}
  }
}

function eePutPayload_(post, payload, status, error, retryCount) {
  var existing=eeGetPayload_(post.id);
  if(eePayloadHasRecommendations_(existing)&&(status!=="READY"||!eePayloadAtLeastAsUseful_(payload,existing)))return false;
  var sheet = eePayloadSheet_();
  var values = sheet.getDataRange().getValues();
  var canonical = eeCanonicalPayloadRowFromValues_(values, post.id);
  var target = canonical ? canonical.rowNumber : values.length + 1;

  var storedPayload = eeEncodePayloadCell_(payload);

  sheet.getRange(target, 1, 1, 8).setValues([[
    String(post.id),
    post.url || "",
    new Date().toISOString(),
    payload.storefront || EE_APPLE_CONFIG.storefront,
    storedPayload,
    status,
    error || "",
    Math.max(0, Number(retryCount || 0))
  ]]);

  CacheService.getScriptCache().remove(
    "ee-apple-payload:" + String(post.id)
  );
  eeClearPublicPayloadCache_(post.id,existing,payload);
  return true;
}

function eeNorm_(value) { return String(value || "").toLowerCase().replace(/[’‘]/g, "'").replace(/[^a-z0-9'+]+/g, " ").replace(/\s+/g, " ").trim(); }
function eeContains_(value, term) { return (" " + eeNorm_(value) + " ").indexOf(" " + eeNorm_(term) + " ") !== -1; }
function eeUnique_(values) { var seen={};return (values||[]).map(function(value){return String(value||"").trim();}).filter(function(value){var key=eeNorm_(value);if(!key||seen[key])return false;seen[key]=true;return true;}); }
function eeEntityProfiles_() { try{return JSON.parse(PropertiesService.getScriptProperties().getProperty("EE_APPLE_ENTITY_PROFILES")||"[]");}catch(error){return [];} }
function eeEntityHints_(post) {
  var reviewed=eeReviewedPostSubjects_(post.id);
  if(reviewed.length)return {primaryArtists:reviewed,people:[],associatedPeople:[],collaborators:[],producers:[],sideProjects:[],relatedArtists:[],articleArtists:reviewed,existingAppleArtistIds:[]};
  var explicit = post.entityHints || post.entities || null;
  if (explicit) return explicit;

  var role = eeTitleRoleRelationship_(post);
  var signals = eeEntitySignalCandidates_(post);
  var selected = eeCachedEntityProfile_(post);
  var acquisitionError = null;

  if (!selected) {
    try {
      selected = eeAcquireEntityProfile_(post);
    } catch (error) {
      acquisitionError = error;
    }
  }

  var strongSignalArtists = signals
    .filter(function(signal) {
      return /title-corroborated label|concert-title-corroborated label|concert title subject|editorial action title subject/i.test(signal.source || "");
    })
    .map(function(signal) {
      return signal.name;
    });

  if (!selected) {
    var fallbackArtists = eeAppleLabelFallbackArtists_(post);
    var primaryArtists = eeUnique_(strongSignalArtists.concat(fallbackArtists || []));

    if (primaryArtists.length) {
      return {
        primaryArtists: primaryArtists,
        people: [],
        associatedPeople: [],
        collaborators: [],
        producers: [],
        sideProjects: [],
        relatedArtists: [],
        articleArtists: primaryArtists,
        existingAppleArtistIds: []
      };
    }

    if (acquisitionError) throw acquisitionError;
    return {};
  }

  var primary = role ? [role.artist] : [];
  var people = role ? [role.person] : [];
  var members = [];
  var collaborators = [];
  var producers = [];
  var sideProjects = [];
  var relatedArtists = [];

  primary = primary.concat(selected.primaryArtists || []);
  people = people.concat(selected.people || []);
  members = members.concat(selected.members || []);
  collaborators = collaborators.concat(selected.collaborators || []);
  producers = producers.concat(selected.producers || []);
  sideProjects = sideProjects.concat(selected.sideProjects || []);
  relatedArtists = relatedArtists.concat(selected.relatedArtists || []);

  var existingPrimaryNorms = {};
  eeUnique_(primary).forEach(function(name) {
    existingPrimaryNorms[eeNorm_(name)] = true;
  });

  strongSignalArtists.forEach(function(name) {
    var normalized = eeNorm_(name);
    if (!normalized) return;
    if (existingPrimaryNorms[normalized]) return;
    primary.push(name);
    existingPrimaryNorms[normalized] = true;
  });

  return {
    primaryArtists: eeUnique_(primary),
    people: eeUnique_(people),
    associatedPeople: eeUnique_(members),
    collaborators: eeUnique_(collaborators),
    producers: eeUnique_(producers),
    sideProjects: eeUnique_(sideProjects),
    relatedArtists: eeUnique_(relatedArtists),
    articleArtists: eeUnique_(strongSignalArtists),
    existingAppleArtistIds: eeUnique_(
      [selected.appleArtistId]
        .concat(selected.existingAppleArtistIds || [])
        .filter(Boolean)
    ).map(String)
  };
}

function eeBuildRelationshipGraph_(hints) {
  var nodes={},edges=[];
  function add(values,type,weight,relationship,source){eeUnique_(values).forEach(function(name){var key=eeNorm_(name),node={id:type+":"+key,name:name,normalizedName:key,type:type,weight:weight,relationship:relationship,source:source||null};if(!nodes[key]||nodes[key].weight<weight)nodes[key]=node;if(source)edges.push({from:eeNorm_(source),to:key,relationship:relationship,weight:weight});});}
  var subject=(hints.people||[])[0]||null,primary=(hints.primaryArtists||[])[0]||null;
  add(hints.people,"PERSON",100,"article subject",null);
  add(hints.primaryArtists,"ARTIST",96,"primary band or artist",subject);
  add(hints.associatedPeople||hints.members,"PERSON",90,"member of primary artist",primary);
  add(hints.articleArtists,"ARTIST",88,"artist explicitly identified in article",null);
  add(hints.sideProjects,"ARTIST",84,"side project",subject);
  add(hints.collaborators,"PERSON",80,"collaborator",primary);
  add(hints.producers,"PERSON",78,"producer or songwriter",primary);
  add(hints.relatedArtists,"ARTIST",76,"associated act",primary);
  return {nodes:Object.keys(nodes).map(function(key){return nodes[key];}).sort(function(a,b){return b.weight-a.weight||a.normalizedName.localeCompare(b.normalizedName);}),edges:edges};
}

function eeArticleAnalysis_(post) {

  var hints = eeEntityHints_(post),
      graph = eeBuildRelationshipGraph_(hints);

  var primaryArtists = eeUnique_(
    []
      .concat(hints.primaryArtists || [])
      .concat(hints.articleArtists || [])
  );

  return {
    postId: String(post.id),
    canonicalUrl: post.url || "",
    title: post.title || "",
    primaryArtists: primaryArtists,
    people: eeUnique_(hints.people || []),
    associatedPeople: eeUnique_(hints.associatedPeople || hints.members || []),
    existingAppleArtistIds: eeUnique_(hints.existingAppleArtistIds || []).map(String),
    relationshipGraph: graph
  };

}
function eeSearchPlan_(analysis, storefront) {
  if(!analysis.relationshipGraph.nodes.length)return [];
  var primary=eeNorm_(analysis.primaryArtists[0]||""),plan=[],seen={};
  function add(node,category,media,entity){var key=[category,media,entity,node.normalizedName,storefront].join("|");if(seen[key])return;seen[key]=true;plan.push({category:category,media:media,entity:entity,term:node.name,intent:node.type,relationship:node.relationship,relationshipWeight:node.weight,storefront:storefront});}
  analysis.relationshipGraph.nodes.filter(function(node){return node.weight>=76;}).forEach(function(node){add(node,"LISTEN","music","album");if(node.normalizedName===primary){add(node,"WATCH","music","musicVideo");add(node,"READ","ebook","ebook");add(node,"READ","audiobook","audiobook");}});
  return plan;
}

function eeRelationshipReason_(query, musicConfirmed) {
  var term=String(query.term||"").trim();
  var relationship=String(query.relationship||"").toLowerCase();
  var reason;

  if(relationship==="article subject"){
    reason=term+" is directly featured in the article.";
  }else if(relationship==="primary band or artist"){
    reason=term+" is the primary band or artist discussed in the article.";
  }else if(relationship==="member of primary artist"){
    reason=term+" is a member of the primary artist discussed in the article.";
  }else if(relationship==="artist explicitly identified in article"){
    reason=term+" is explicitly identified as a musical artist in the article.";
  }else if(relationship==="side project"){
    reason=term+" is a side project connected to the article subject.";
  }else if(relationship==="collaborator"){
    reason=term+" is a collaborator connected to the primary artist.";
  }else if(relationship==="producer or songwriter"){
    reason=term+" is a producer or songwriter connected to the primary artist.";
  }else if(relationship==="associated act"){
    reason=term+" is an associated act connected to the primary artist.";
  }else{
    reason=term+" has a verified musical relationship to the article subject.";
  }

  if(musicConfirmed)reason+=" Apple metadata confirms the musical identity.";
  return reason;
}

function eeCandidate_(raw, query, analysis) {
  var id=raw.collectionId||raw.trackId||raw.artistId;
  var title=raw.collectionName||raw.trackName||raw.artistName||"";
  var creator=raw.artistName||raw.sellerName||"";
  var fullDescription=String(raw.description||"").replace(/<[^>]+>/g," ").replace(/\s+/g," ").trim();
  var description=fullDescription.slice(0,800);
  var url=raw.collectionViewUrl||raw.trackViewUrl||raw.artistViewUrl||"";
  var combined=[title,creator,fullDescription].join(" ");
  var genres=(raw.genres||[raw.primaryGenreName||""]).join(" ");
  var primary=eeNorm_(analysis.primaryArtists[0]||"");
  var exactPrimaryCreator=eeNorm_(creator)===primary;
  if((query.category==="WATCH"||query.category==="READ")&&eeNorm_(query.term||"")!==primary)return null;
  var verifiedArtistId=String((analysis.existingAppleArtistIds||[])[0]||""),candidateArtistId=String(raw.artistId||raw.collectionArtistId||"");
  var exactPrimaryArtistId=!!(verifiedArtistId&&candidateArtistId&&candidateArtistId===verifiedArtistId);
  if(verifiedArtistId&&candidateArtistId&&exactPrimaryCreator&&(query.category==="LISTEN"||query.category==="WATCH")&&candidateArtistId!==verifiedArtistId)return null;
  var relationshipMatch=query.relationshipWeight&&(
    query.category==="LISTEN"
      ? (exactPrimaryArtistId||eeNorm_(creator)===eeNorm_(query.term))
      : query.category==="READ"
        ? (eeNorm_(creator)===eeNorm_(query.term)||(query.intent==="PERSON"&&eeContains_(title,query.term)))
        : query.category==="WATCH"&&query.entity==="musicVideo"
          ? eeNorm_(creator)===eeNorm_(query.term)
          : ([].concat(raw.cast||[]).concat(raw.performers||[]).concat(raw.director||[]).some(function(name){return eeNorm_(name)===eeNorm_(query.term);})||(/documentary|documentaire|concert film|live concert|portrait|biograph/.test(eeNorm_(fullDescription))&&eeContains_(fullDescription,query.term)))
  );
  var score=0,tier="",reason="",readFallback=false;

  if(query.category==="READ"){
    var earlyReadTitle=eeNorm_(title);
    var earlyPrimaryPattern=primary?primary.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"):"";
    if(/my dead dad|types of jokes|humor techniques/.test(earlyReadTitle))return null;
    if(earlyPrimaryPattern&&new RegExp("\\bv\\s+"+earlyPrimaryPattern+"\\b").test(earlyReadTitle))return null;
  }

  if(query.category==="LISTEN"&&(exactPrimaryCreator||exactPrimaryArtistId)){
    score=/greatest|compilation|karaoke|tribute/i.test(title)?93:96;
    tier="DIRECT";
    reason="Official release by the primary artist in the configured storefront.";
  } else if(query.category==="WATCH"&&query.entity==="musicVideo"&&exactPrimaryCreator){
    score=88;
    tier="CLOSELY_RELATED";
    reason="Official Apple Music video by the primary artist in the configured storefront.";
  } else {
    for(var subjectIndex=0;subjectIndex<analysis.people.length&&!score;subjectIndex+=1){
      var person=analysis.people[subjectIndex];if((query.category==="WATCH"||query.category==="READ")&&eeNorm_(person)!==primary)continue;
      var credited=[].concat(raw.cast||[]).concat(raw.performers||[]).concat(raw.director||[]).some(function(name){return eeNorm_(name)===eeNorm_(person);});
      if((query.category!=="WATCH"&&eeContains_(title,person))||(query.category==="WATCH"&&credited)){
        score=92;tier="DIRECT";reason=query.category==="WATCH"?"Apple cast or credits identify the article subject.":"Apple title directly names the article subject.";
      }
    }

    if(!score&&query.category==="READ"&&relationshipMatch){
      var normalizedGenres=eeNorm_(genres);
      var relationshipMetadata=eeNorm_([title,fullDescription].join(" "));
      var musicGenre=/\bmusic\b|\bmusique\b/.test(normalizedGenres);
      var musicianSpecific=/\bmusician\b|\bguitarist\b|\bdrummer\b|\bbassist\b|\bcomposer\b|\bsongwriter\b|\bsinger\b|\bvocalist\b|\bmusic theory\b|\brecording artist\b|\bdiscograph\b|\balbum\b|\bconcert\b/.test(relationshipMetadata);

      if(musicGenre||musicianSpecific){
        score=Math.min(89,Number(query.relationshipWeight));
        tier=score>=84?"CLOSELY_RELATED":"CONTEXTUAL";
        reason=eeRelationshipReason_(query,true);
      }
    } else if(!score&&relationshipMatch){
      score=Math.min(89,Number(query.relationshipWeight));
      tier=score>=84?"CLOSELY_RELATED":"CONTEXTUAL";
      reason=eeRelationshipReason_(query,false);
    }
  }

  if(!score&&query.category==="READ"&&primary&&eeContains_(combined,primary)){
    var normalizedTitle=eeNorm_(title);
    var normalizedDescription=eeNorm_(fullDescription);
    var normalizedGenres2=eeNorm_(genres);
    var mentions=normalizedDescription.split(primary).length-1;
    var primaryPattern=primary.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
    var disallowed=new RegExp("\\bv\\s+"+primaryPattern+"\\b").test(normalizedTitle)||/my dead dad|types of jokes|humor techniques/.test(normalizedTitle);
    var broadSurvey=new RegExp("\\bfrom\\b.+\\bto "+primaryPattern+"\\b").test(normalizedTitle);
    var primaryInTitle=eeContains_(title,primary);
    var musicGenre2=/\bmusic\b|\bmusique\b/.test(normalizedGenres2);
    var readMusicMetadata=/\bmusician\b|\bguitarist\b|\bdrummer\b|\bbassist\b|\bcomposer\b|\bsongwriter\b|\bsinger\b|\bvocalist\b|\brecording artist\b|\bdiscograph\b|\balbum\b|\bconcert\b|\brock band\b|\bmetal band\b|\bmusical artist\b/.test(normalizedDescription);
    var titleMusicMatch=primaryInTitle&&!broadSurvey&&(musicGenre2||(mentions>=1&&readMusicMetadata));

    if(disallowed)return null;

    if(exactPrimaryCreator||titleMusicMatch){
      score=94;
      tier="DIRECT";
      reason=exactPrimaryCreator?"Apple Books item is by the primary artist.":"Apple title and music-specific metadata directly concern the primary artist.";
    } else if(mentions>=2&&musicGenre2){
      score=68;
      tier="CONTEXTUAL";
      readFallback=true;
      reason="A music-specific Apple Books item substantially features the primary artist.";
    } else if(broadSurvey&&musicGenre2){
      score=62;
      tier="CONTEXTUAL";
      readFallback=true;
      reason="A broader music study explicitly includes the primary artist.";
    } else {
      return null;
    }

  } else if(!score&&query.category==="WATCH"&&primary&&eeContains_(combined,primary)){
    var watchCredits=[].concat(raw.cast||[]).concat(raw.performers||[]).concat(raw.director||[]);
    var credited=watchCredits.some(function(name){return eeNorm_(name)===primary;});
    var described=eeNorm_(fullDescription).split(primary).length>2&&/documentary|documentaire|concert film|live concert|portrait|biograph/.test(eeNorm_(fullDescription));
    if(!credited&&!described)return null;
    score=credited?97:96;tier="DIRECT";reason=credited?"Apple cast or credits identify the primary artist.":"Apple metadata describes substantial long-form content about the primary artist.";
  }

  var minimum={LISTEN:82,WATCH:78,READ:60}[query.category];
  if(!id||!title||!url||score<minimum||(query.category==="LISTEN"&&/\s-\sSingle$/i.test(title)))return null;

  var affiliateUrl=eeAffiliateUrl_(query.category,url);if(!affiliateUrl)return null;
  var priceValue=raw.collectionPrice!=null?raw.collectionPrice:(raw.trackPrice!=null?raw.trackPrice:raw.price);

  return {
    stableId:String(id),
    appleArtistId:String(raw.artistId||raw.collectionArtistId||"")||null,
    category:query.category,
    title:title,
    creator:creator,
    mediaType:raw.kind||raw.collectionType||raw.wrapperType||query.entity,
    artworkUrl:String(raw.artworkUrl512||raw.artworkUrl100||raw.artworkUrl60||"").replace("/100x100bb.","/600x600bb."),
    canonicalAppleUrl:url,
    url:affiliateUrl,
    storefront:query.storefront,
    price:(typeof priceValue==="number"&&priceValue>=0)?{value:priceValue,currency:raw.currency||null,formatted:raw.formattedPrice||null}:null,
    relevanceTier:tier,
    relevanceScore:score,
    relevanceReason:reason,
    relationshipContext:reason,
    readFallback:readFallback,
    releaseDate:raw.releaseDate||null,
    publisher:raw.publisher||null,
    narrator:raw.narrator||null,
    director:raw.director||null,
    cast:raw.cast||null,
    description:description||null
  };
}


function eeAppleAffiliateSetParam_(value,key,paramValue){
  var url=String(value||"");
  var hash="";
  var hashAt=url.indexOf("#");

  if(hashAt!==-1){
    hash=url.slice(hashAt);
    url=url.slice(0,hashAt);
  }

  var escapedKey=String(key).replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
  var pattern=new RegExp("([?&])"+escapedKey+"=[^&#]*","i");
  var replacement="$1"+key+"="+encodeURIComponent(String(paramValue));

  if(pattern.test(url)){
    url=url.replace(pattern,replacement);
  } else {
    url+=(url.indexOf("?")===-1?"?":"&")+key+"="+encodeURIComponent(String(paramValue));
  }

  return url+hash;
}

function eeAffiliateUrl_(category,value){
  var raw=String(value||"");
  if(!raw)return raw;

  var hostMatch=raw.match(/^https?:\/\/([^\/?#]+)/i);
  if(!hostMatch)return raw;

  var host=String(hostMatch[1]||"").toLowerCase();

  if(
    (category==="LISTEN"||category==="WATCH") &&
    /(^|\.)music\.apple\.com$/.test(host)
  ){
    var musicUrl=raw.replace(
      /^https?:\/\/[^\/?#]+/i,
      "https://geo.music.apple.com"
    );

    musicUrl=eeAppleAffiliateSetParam_(musicUrl,"at","1010lScn");
    musicUrl=eeAppleAffiliateSetParam_(musicUrl,"app","music");
    musicUrl=eeAppleAffiliateSetParam_(musicUrl,"ct","ee-related");
    musicUrl=eeAppleAffiliateSetParam_(musicUrl,"ls","1");

    return musicUrl;
  }

  if(category==="LISTEN"&&/(^|\.)itunes\.apple\.com$/.test(host)){
    var musicUrl=raw;

    musicUrl=eeAppleAffiliateSetParam_(musicUrl,"at","1010lScn");
    musicUrl=eeAppleAffiliateSetParam_(musicUrl,"app","music");
    musicUrl=eeAppleAffiliateSetParam_(musicUrl,"ct","ee-related");
    musicUrl=eeAppleAffiliateSetParam_(musicUrl,"ls","1");

    return musicUrl;
  }

  if(category==="WATCH"&&/(^|\.)(?:tv\.apple\.com|itunes\.apple\.com)$/.test(host)){
    var tvUrl=eeAppleAffiliateSetParam_(raw,"at","1010lScn");
    tvUrl=eeAppleAffiliateSetParam_(tvUrl,"ct","ee-related");
    return tvUrl;
  }

  if(category==="READ"&&/(^|\.)(?:books\.apple\.com|itunes\.apple\.com)$/.test(host)){
    return /(?:[?&])at=1010lScn(?:[&#]|$)/i.test(raw)?raw:"";
  }

  return raw;
}

function eeApplyReadFallbackPolicy_(items){
  var stronger=items.filter(function(item){return !item.readFallback;});
  return stronger.length>=8?stronger:items;
}

function eePrimaryExactArtistIds_(analysis,rows){
  var primary=eeNorm_(analysis.primaryArtists[0]||"");
  var ids=(analysis.existingAppleArtistIds||[]).map(String);

  (rows||[]).forEach(function(raw){
    if(eeNorm_(raw.artistName||"")!==primary)return;
    var id=raw.artistId||raw.collectionArtistId;
    if(id)ids.push(String(id));
  });

  return eeUnique_(ids).slice(0,8);
}

function eeAddCandidateToMap_(map,raw,query,analysis){
  var item=eeCandidate_(raw,query,analysis);
  if(!item)return false;

  var key=(item.category==="LISTEN"||item.category==="WATCH")
    ? item.category+":"+eeNorm_(item.creator)+"|"+eeNorm_(item.title)
    : item.category+":"+item.stableId;

  if(!map[key]||item.relevanceScore>map[key].relevanceScore){map[key]=item;}
  return true;
}

function eePrimaryLookupQuery_(analysis,storefront,category,entity){
  return {
    category:category,
    media:"music",
    entity:entity,
    term:analysis.primaryArtists[0]||"",
    intent:"PRIMARY_ARTIST",
    relationship:"primary band or artist",
    relationshipWeight:100,
    storefront:storefront
  };
}

function eeGeneratePayloadLegacy_(post) {
  var analysis=eeArticleAnalysis_(post);
  var settings=eeAppleSettings_();
  var plan=eeSearchPlan_(analysis,settings.storefront);
  if ((analysis.primaryArtists || []).length > 1) {
  var primarySet = {};
  analysis.primaryArtists.forEach(function(name) {
    primarySet[eeNorm_(name)] = true;
  });

  plan = plan.filter(function(query) {
    return query.intent === "ARTIST" &&
           primarySet[eeNorm_(query.term || "")];
  });
}
  var map={},musicResults=[];
  var diagnostics={primaryArtists:analysis.primaryArtists.slice(),identity:null,searchIntents:plan.map(function(query){return query.category+":"+query.entity+":"+query.term;}),rawResultCount:0,acceptedCount:0,rejectedCount:0,relationshipRejectedCount:0,rejectionReasons:{}};

  plan.forEach(function(query){
    var queryDiagnostic=eeDiscoveryDiagnosticQuery_(query);
    var response=eeAppleSearch_(query);
    eeDiscoveryDiagnosticCandidates_(queryDiagnostic,response);

    if(query.category==="LISTEN"){
      musicResults=musicResults.concat(response.results||[]);
    }

    diagnostics.rawResultCount+=(response.results||[]).length;
    (response.results||[]).forEach(function(raw){
      if(eeAddCandidateToMap_(map,raw,query,analysis)){diagnostics.acceptedCount+=1;eeDiscoveryDiagnosticDecision_(queryDiagnostic,true,"QUALIFYING_RELATIONSHIP");}
      else{diagnostics.rejectedCount+=1;diagnostics.relationshipRejectedCount+=1;diagnostics.rejectionReasons.NO_QUALIFYING_RELATIONSHIP=(diagnostics.rejectionReasons.NO_QUALIFYING_RELATIONSHIP||0)+1;eeDiscoveryDiagnosticDecision_(queryDiagnostic,false,"NO_QUALIFYING_RELATIONSHIP");}
    });
  });

  var exactPrimaryIds=eePrimaryExactArtistIds_(analysis,musicResults);
  var expandedAlbums=[];

  if(exactPrimaryIds.length){
    try{
      var expandedResponse=eeAppleLookup_({
        ids:exactPrimaryIds,
        entity:"album",
        storefront:settings.storefront
      });

      expandedAlbums=(expandedResponse.results||[]).filter(function(raw){
        return raw.collectionId &&
          eeNorm_(raw.artistName||"")===eeNorm_(analysis.primaryArtists[0]||"");
      });

      musicResults=musicResults.concat(expandedAlbums);
    }catch(error){if(error&&error.retryable)throw error;expandedAlbums=[];}
  }

  var identity=eeResolveIdentity_(analysis,musicResults);
  diagnostics.identity=identity;

  if(identity.level==="HIGH"){
    Object.keys(map).forEach(function(key){
      var item=map[key];

      if(
        item.relevanceTier==="DIRECT" &&
        (item.category==="LISTEN"||item.category==="WATCH") &&
        item.appleArtistId &&
        String(item.appleArtistId)!==String(identity.artistId) &&
        eeNorm_(item.creator||"")===eeNorm_(analysis.primaryArtists[0]||"")
      ){
        delete map[key];
      }
    });

    var directAlbumRows=expandedAlbums.filter(function(raw){
      return String(raw.artistId||raw.collectionArtistId||"")===
        String(identity.artistId);
    });

    if(!directAlbumRows.length&&identity.artistId){
      try{
        var directAlbumResponse=eeAppleLookup_({
          ids:[identity.artistId],
          entity:"album",
          storefront:settings.storefront
        });

        directAlbumRows=(directAlbumResponse.results||[]).filter(function(raw){
          return raw.collectionId &&
            String(raw.artistId||raw.collectionArtistId||"")===
              String(identity.artistId);
        });
      }catch(error){if(error&&error.retryable)throw error;directAlbumRows=[];}
    }

    var albumQuery=eePrimaryLookupQuery_(
      analysis,
      settings.storefront,
      "LISTEN",
      "album"
    );

    directAlbumRows.forEach(function(raw){
      eeAddCandidateToMap_(map,raw,albumQuery,analysis);
    });

    if(identity.artistId){
      try{
        var videoResponse=eeAppleLookup_({
          ids:[identity.artistId],
          entity:"musicVideo",
          storefront:settings.storefront
        });

        var videoQuery=eePrimaryLookupQuery_(
          analysis,
          settings.storefront,
          "WATCH",
          "musicVideo"
        );

        (videoResponse.results||[]).forEach(function(raw){
          if(!raw.trackId)return;
          if(String(raw.kind||"").toLowerCase()!=="music-video")return;
          if(
            String(raw.artistId||raw.collectionArtistId||"")!==
            String(identity.artistId)
          )return;
          eeAddCandidateToMap_(map,raw,videoQuery,analysis);
        });
      }catch(error){if(error&&error.retryable)throw error;}
    }
    try{
      eeAppleTvSearch_(analysis.primaryArtists[0]||"",settings.storefront).forEach(function(item){
        var key="WATCH:tv:"+String(item.stableId);
        if(!map[key]||item.relevanceScore>map[key].relevanceScore)map[key]=item;
      });
    }catch(error){if(error&&error.retryable)throw error;}
  }else{
    Object.keys(map).forEach(function(key){
      if(map[key].relevanceTier==="DIRECT"){
        delete map[key];
      }
    });
  }

  var order={DIRECT:0,CLOSELY_RELATED:1,CONTEXTUAL:2};
  var groups={LISTEN:[],WATCH:[],READ:[]};

  Object.keys(map).forEach(function(key){
    groups[map[key].category].push(map[key]);
  });

  var categories=[];

  ["LISTEN","WATCH","READ"].forEach(function(category){
    if(category==="READ"){
      groups[category]=eeApplyReadFallbackPolicy_(groups[category]);
    }

    groups[category].sort(function(a,b){
      return eePrimaryRecommendationRank_(a,analysis.primaryArtists,[identity.artistId])-eePrimaryRecommendationRank_(b,analysis.primaryArtists,[identity.artistId]) ||
        order[a.relevanceTier]-order[b.relevanceTier] ||
        b.relevanceScore-a.relevanceScore ||
        a.title.localeCompare(b.title) ||
        String(a.stableId).localeCompare(String(b.stableId));
    });

    if(groups[category].length){
      categories.push({category:category,items:groups[category]});
    }
  });

  diagnostics.finalCategoryCounts={};
  categories.forEach(function(group){diagnostics.finalCategoryCounts[group.category]=group.items.length;});
  diagnostics.emptyClassification=categories.length?null:eeEmptyClassification_(diagnostics);
  return {
    schemaVersion:1,
    generationVersion:EE_APPLE_CONFIG.generationVersion,
    generatedAt:new Date().toISOString(),
    postId:String(post.id),
    canonicalUrl:post.url||"",
    storefront:settings.storefront,
    subject:{
      title:post.title||"",
      primaryArtists:analysis.primaryArtists,
      people:analysis.people
    },
    identity:identity,
    categories:categories,
    diagnostics:diagnostics
  };
}

var EE_APPLE_ARTIST_REGISTRY=Object.freeze({"schemaVersion":1,"contentIndexSchema":2,"generatedAt":"2026-10-01T23:02:58Z","structuralLabels":["ad","advertisement","album","album review","alt-country","alt-rock","alternative","alternative rock","americana","announcement","apple music","banjo","bass","black metal","blues","blues rock","classic rock","concert","concert review","country","death metal","doom","electric eye","festival","folk","friday's playlist","funk","fusion","garage","goth","gothic","guitar","guitarist","hard rock","hardcore","heavy metal","interview","jazz","jazz rock","live report","live review","metal","metalcore","new wave","news","nwobhm","obituary","opener","opening","opening act","paris","photo","photography","photos","pic","pics","pictures","playlist","pop","pop rock","prog","prog rock","progressive rock","punk","punk rock","rap","record","review","rock","rock n' roll","single","soul","southern rock","stoner","thrash","thrash metal","tour","tour dates","video","youtube"],"artists":[{"schemaVersion":1,"canonicalName":"3OH!3","slug":"3oh-3","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8049342004393252062"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8049342004393252062"],"articleUrls":["https://www.electriceyerock.com/2026/08/3oh3-capital-one-city-parks-foundation.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"49 Winchester","slug":"49-winchester","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6365286052928995948"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6365286052928995948"],"articleUrls":["https://www.electriceyerock.com/2023/10/49-winchester-la-cigale-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"A-Ha","slug":"a-ha","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1380211764682900128","8051018447501217665"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8051018447501217665"],"articleUrls":["https://www.electriceyerock.com/2025/06/a-ha-frontman-morten-harket-reveals.html","https://www.electriceyerock.com/2022/05/a-ha-le-zenith-paris-may-7th-2022.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"A Perfect Circle","slug":"a-perfect-circle","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["504008094814492626"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["504008094814492626"],"articleUrls":["https://www.electriceyerock.com/2026/06/a-perfect-circle-hellfest-clisson-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"A Place To Bury Strangers","slug":"a-place-to-bury-strangers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1344115650770811268","7900475818871454508"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7900475818871454508"],"articleUrls":["https://www.electriceyerock.com/2026/03/new-place-to-bury-strangers-single-and.html","https://www.electriceyerock.com/2025/04/a-place-to-bury-strangers-trabendo.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Abbath","slug":"abbath","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6288040060233094991","5084575298048159186","2892515347434524677"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6288040060233094991","2892515347434524677"],"articleUrls":["https://www.electriceyerock.com/2026/04/abbath-la-machine-du-moulin-rouge-paris.html","https://www.electriceyerock.com/2025/10/hypocrisy-abbath-vomitory-and-vreid.html","https://www.electriceyerock.com/2024/01/abbath-trabendo-paris-january-19th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Abel Selaocoe","slug":"abel-selaocoe","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8993843551134743605"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/02/album-review-abel-selaocoe-hymns-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Aborted","slug":"aborted","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7460309239277448152"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7460309239277448152"],"articleUrls":["https://www.electriceyerock.com/2026/09/aborted-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Absu","slug":"absu","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["8697992859196451400","6377247503591080765","1163451702371373593"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6377247503591080765"],"articleUrls":["https://www.electriceyerock.com/2025/12/absu-30-years-of-sun-of-tiphareth.html","https://www.electriceyerock.com/2025/12/absu-backstage-by-mill-paris-december.html","https://www.electriceyerock.com/2025/09/absu-on-tour-to-celebrate-30-years-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"AC/DC","slug":"ac-dc","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["955945727115433257","146942856826664863","7246169822937525098","1342756235464456825","5856958886926760162"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1342756235464456825","5856958886926760162"],"articleUrls":["https://www.electriceyerock.com/2026/08/ex-acdc-drummer-chris-slade-retires.html","https://www.electriceyerock.com/2020/11/acdc-power-up.html","https://www.electriceyerock.com/2016/05/acdc-feat-axl-rose-stade-velodrome.html","https://www.electriceyerock.com/2015/05/acdc-stade-de-france-st-denis-may-26.html","https://www.electriceyerock.com/2015/05/acdc-stade-de-france-st-denis-may-23.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"AC/DC feat. Axl Rose","slug":"ac-dc-feat-axl-rose","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7246169822937525098"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2016/05/acdc-feat-axl-rose-stade-velodrome.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Accept","slug":"accept","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4764892954578494180","1697396270389337919"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1697396270389337919"],"articleUrls":["https://www.electriceyerock.com/2026/09/accept-teutonic-titans-in-paris.html","https://www.electriceyerock.com/2026/06/accept-hellfest-clisson-june-19th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ace Frehley","slug":"ace-frehley","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6291159384653057429","2494346226766657549","7180087792671001497"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7180087792671001497"],"articleUrls":["https://www.electriceyerock.com/2025/10/fridays-playlist-rip-space-ace.html","https://www.electriceyerock.com/2025/10/rip-ace-frehley.html","https://www.electriceyerock.com/2018/08/ace-frehley-greek-theatre-los-angeles.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Acid Bath","slug":"acid-bath","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7350401896256087661"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7350401896256087661"],"articleUrls":["https://www.electriceyerock.com/2026/06/acid-bath-hellfest-clisson-june-21st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Adam Bomb","slug":"adam-bomb","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6924307365258521008"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6924307365258521008"],"articleUrls":["https://www.electriceyerock.com/2026/07/adam-bomb-la-dame-de-canton-paris-july.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Afghan Whigs","slug":"afghan-whigs","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2574892090471103284","6134462340113652757"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2574892090471103284"],"articleUrls":["https://www.electriceyerock.com/2026/09/afghan-whigs-trabendo-paris-september.html","https://www.electriceyerock.com/2026/06/afghan-whigs-return-to-paris-with-ed.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Afterdrive","slug":"afterdrive","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7136066562633639877"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7136066562633639877"],"articleUrls":["https://www.electriceyerock.com/2026/04/afterdrive-alhambra-paris-april-24th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Agnostic Front","slug":"agnostic-front","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["9223116376581303395","6130280076053970627","6311401349434781429","6160538889638990107"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9223116376581303395","6311401349434781429"],"articleUrls":["https://www.electriceyerock.com/2026/06/agnostic-front-hellfest-clisson-june.html","https://www.electriceyerock.com/2026/02/agnostic-front-conversation-with-roger.html","https://www.electriceyerock.com/2026/02/agnostic-front-le-forum-vaureal.html","https://www.electriceyerock.com/2025/10/agnostic-front-to-deliver-shot-of-nyhc.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ags Connolly","slug":"ags-connolly","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4829557397817616787"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4829557397817616787"],"articleUrls":["https://www.electriceyerock.com/2023/09/ags-connolly-cafe-de-la-danse-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Alain Johannes","slug":"alain-johannes","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["627495749006323358","7950534504082306041","6334822891227587739"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7950534504082306041"],"articleUrls":["https://www.electriceyerock.com/2025/12/a-conversation-with-drink-sea.html","https://www.electriceyerock.com/2025/11/alain-johannes-supersonic-records-paris.html","https://www.electriceyerock.com/2025/09/a-double-dose-of-alain-johannes-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Alain Souchon","slug":"alain-souchon","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3193678338922733540","107331801455873729"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["107331801455873729"],"articleUrls":["https://www.electriceyerock.com/2026/05/renaud-et-ses-invites-le-zenith-paris.html","https://www.electriceyerock.com/2018/06/derniere-de-plus-pres-de-toi-radio-nova.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Alberta Cross","slug":"alberta-cross","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1251387722955394760"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1251387722955394760"],"articleUrls":["https://www.electriceyerock.com/2025/03/alberta-cross-alhambra-paris-march-30th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Alice Cooper","slug":"alice-cooper","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Hollywood Vampires"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":16,"articleIds":["5281502065722606855","7625644598739536459","8058070843325432654","2251548094099727704","5255476385710422223","7731741071475149900","4421320008573648684","1141613613739830239","4632192447619681790","1836146200851918953","6840481356925569921","7549708975977909650","3267356194098094593","956968394353413210","2669427691178328163","341873997760119461"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8058070843325432654","4421320008573648684","6840481356925569921","7549708975977909650","3267356194098094593","956968394353413210","341873997760119461"],"articleUrls":["https://www.electriceyerock.com/2026/09/crossbone-skully-are-condemned-to-rock.html","https://www.electriceyerock.com/2026/09/hollywood-vampires-doc-to-premiere-next.html","https://www.electriceyerock.com/2026/06/alice-cooper-hellfest-clisson-june-18th.html","https://www.electriceyerock.com/2026/03/new-alice-cooper-autobiography-due-out.html","https://www.electriceyerock.com/2025/07/album-review-alice-cooper-revenge-of.html","https://www.electriceyerock.com/2025/04/original-alice-cooper-band-reunites-for.html","https://www.electriceyerock.com/2024/10/alice-cooper-zenith-paris-october-2nd.html","https://www.electriceyerock.com/2023/06/backstage-with-hollywood-vampires.html","https://www.electriceyerock.com/2020/09/fridays-playlist-mixing-desk-hero-bob.html","https://www.electriceyerock.com/2019/10/friday-thursdays-playlist-happy.html","https://www.electriceyerock.com/2019/09/alice-cooper-la-seine-musicale-boulogne.html","https://www.electriceyerock.com/2018/08/alice-cooper-greek-theater-los-angeles.html","https://www.electriceyerock.com/2017/12/alice-cooper-olympia-paris-december-7th.html","https://www.electriceyerock.com/2017/12/alice-cooper-salle-pleyel-paris.html","https://www.electriceyerock.com/2017/12/the-alice-cooper-band-pre-show-party-la.html","https://www.electriceyerock.com/2017/11/alice-cooper-sse-arena-wembley-london.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Alicia Witt","slug":"alicia-witt","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7419637610516942612"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7419637610516942612"],"articleUrls":["https://www.electriceyerock.com/2026/08/alicia-witt-mixtape-paris-august-25th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Alien Weaponry","slug":"alien-weaponry","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9036691935387243159"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9036691935387243159"],"articleUrls":["https://www.electriceyerock.com/2026/03/alien-weaponry-le-zenith-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ally Venable","slug":"ally-venable","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["8883816056785056555","6427816285543055245","638494415631104075"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["638494415631104075"],"articleUrls":["https://www.electriceyerock.com/2026/09/ally-venable-livestream-concert-from.html","https://www.electriceyerock.com/2025/01/ally-venable-announces-new-album-power.html","https://www.electriceyerock.com/2024/02/ally-venable-new-morning-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Alt-J","slug":"alt-j","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2648051882616256282"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2648051882616256282"],"articleUrls":["https://www.electriceyerock.com/2022/11/alt-j-zenith-paris-november-22nd-2022.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Alter Bridge","slug":"alter-bridge","aliases":[],"alternateSpellings":[],"members":["Mark Tremonti","Myles Kennedy"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["2600498605111547283","9117204615076826719"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9117204615076826719"],"articleUrls":["https://www.electriceyerock.com/2026/01/album-review-alter-bridge-alter-bridge.html","https://www.electriceyerock.com/2022/11/alter-bridge-palais-des-sports-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ambré","slug":"ambre","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2397921433111949345"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2397921433111949345"],"articleUrls":["https://www.electriceyerock.com/2026/08/ambre-le-trianon-paris-august-31st-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ambrose Akinmusire Quintet","slug":"ambrose-akinmusire-quintet","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7229429368237563010"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7229429368237563010"],"articleUrls":["https://www.electriceyerock.com/2015/02/ambrose-akinmusire-quintet-maison-des.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Amy MacDonald","slug":"amy-macdonald","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2719861753096998824"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2719861753096998824"],"articleUrls":["https://www.electriceyerock.com/2019/03/amy-macdonald-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ancient","slug":"ancient","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1076562955191747802","1163451702371373593"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1076562955191747802"],"articleUrls":["https://www.electriceyerock.com/2025/12/ancient-backstage-by-mill-paris.html","https://www.electriceyerock.com/2025/09/absu-on-tour-to-celebrate-30-years-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"... And You Will Know Us By The Trail Of Dead","slug":"and-you-will-know-us-by-the-trail-of-dead","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5360407954457463889","3827561989088036957"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/02/5-questions-with-autry-fulbright-ii-of.html","https://www.electriceyerock.com/2019/01/and-you-will-know-us-by-trail-of-dead.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Andy Bell","slug":"andy-bell","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7668025732610243377"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-andy-bell-pinball-wanderer.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Andy Fairweather-Low and the Low Riders","slug":"andy-fairweather-low-and-the-low-riders","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4049128371056553853"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/05/andy-fairweather-low-and-low-riders.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ange","slug":"ange","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8280766367239870439"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8280766367239870439"],"articleUrls":["https://www.electriceyerock.com/2020/01/ange-le-trianon-paris-31-janitor-2020.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Angelmaker","slug":"angelmaker","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7869594705740165930"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7869594705740165930"],"articleUrls":["https://www.electriceyerock.com/2025/03/angelmaker-glazart-paris-march-7th-2025.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Anneke van Giersbergen","slug":"anneke-van-giersbergen","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1752640752784708831","5029540645157597784"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5029540645157597784"],"articleUrls":["https://www.electriceyerock.com/2025/10/the-gathering-to-celebrate-30-years-of.html","https://www.electriceyerock.com/2022/04/anneke-van-giersbergen-petit-bain-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Anthrax","slug":"anthrax","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["5964845062172455760","102355838428625003","8514374804181020959"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["102355838428625003","8514374804181020959"],"articleUrls":["https://www.electriceyerock.com/2026/08/check-out-new-anthrax-video-here.html","https://www.electriceyerock.com/2026/06/anthrax-hellfest-clisson-june-20th-2026.html","https://www.electriceyerock.com/2017/03/anthrax-elysee-montmartre-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Arch Enemy","slug":"arch-enemy","aliases":[],"alternateSpellings":[],"members":["Michael Amott"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":3,"articleIds":["5715497009923216987","2767284568222288723","6170815793231485177"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6170815793231485177"],"articleUrls":["https://www.electriceyerock.com/2026/02/arch-enemy-announces-new-singer-and.html","https://www.electriceyerock.com/2025/11/arch-enemy-parts-ways-with-singer.html","https://www.electriceyerock.com/2024/10/arch-enemy-zenith-paris-october-8th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ariel Pink","slug":"ariel-pink","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8092554799868897068"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8092554799868897068"],"articleUrls":["https://www.electriceyerock.com/2015/03/ariel-pink-trabendo-paris-march-2nd-2015.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Asgeir","slug":"asgeir","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7792660971598158514"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7792660971598158514"],"articleUrls":["https://www.electriceyerock.com/2025/09/asgeir-casino-de-paris-september-28th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ash","slug":"ash","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["833753340172188785","1535403539868523599","6173788947905613410"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6173788947905613410"],"articleUrls":["https://www.electriceyerock.com/2026/09/ash-unearth-long-lost-song-for-1977s.html","https://www.electriceyerock.com/2025/10/ash-share-video-for-ad-astra-feat.html","https://www.electriceyerock.com/2023/12/ash-petit-bain-paris-december-11th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Attic","slug":"attic","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["79240955651498036"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["79240955651498036"],"articleUrls":["https://www.electriceyerock.com/2024/02/attic-petit-bain-paris-february-16th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Attila Csihar","slug":"attila-csihar","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Mayhem"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":["Black Metal","Metal"],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist identity/genre","Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["4824964011678406265","2702510854733369571"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/11/attila-csihar-iggor-cavalera-mains.html","https://www.electriceyerock.com/2025/07/attila-csihar-and-iggor-cavalera-team.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Audrey Hobert","slug":"audrey-hobert","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2034642741087801407","6448647177496316400"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6448647177496316400"],"articleUrls":["https://www.electriceyerock.com/2026/09/charli-xcx-brings-music-fashion-film.html","https://www.electriceyerock.com/2026/03/audrey-hobert-le-trianon-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Audrey McGraw","slug":"audrey-mcgraw","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6717717722773281013"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6717717722773281013"],"articleUrls":["https://www.electriceyerock.com/2025/07/audrey-mcgraw-le-trianon-paris-july-7th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Aura Noir","slug":"aura-noir","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2963101639779599105"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2963101639779599105"],"articleUrls":["https://www.electriceyerock.com/2026/06/aura-noir-hellfest-clisson-june-20th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Avantasia","slug":"avantasia","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8067870399593081496","859457699916301749"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/02/album-review-avantasia-here-be-dragons.html","https://www.electriceyerock.com/2025/02/tobias-sammetts-avantasia-new-album-and.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Avatar","slug":"avatar","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3393132238230191595","2904953285468478888"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3393132238230191595","2904953285468478888"],"articleUrls":["https://www.electriceyerock.com/2026/03/avatar-le-zenith-paris-march-7th-2026.html","https://www.electriceyerock.com/2025/07/avatar-la-defense-arena-nanterre-july.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Axl Rose","slug":"axl-rose","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["AC/DC"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["7246169822937525098"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2016/05/acdc-feat-axl-rose-stade-velodrome.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ayron Jones","slug":"ayron-jones","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4460939711604008958","4458741023074812467"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4460939711604008958","4458741023074812467"],"articleUrls":["https://www.electriceyerock.com/2022/07/ayron-jones-hippodrome-de-longchamp.html","https://www.electriceyerock.com/2021/11/ayron-jones-new-morning-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Backyard Babies","slug":"backyard-babies","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5918152172675057784"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-backyard-babies-sliver-and.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bad Religion","slug":"bad-religion","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7747051418479519171","2054526754247317188"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7747051418479519171"],"articleUrls":["https://www.electriceyerock.com/2024/07/bad-religion-elysee-montmartre-paris.html","https://www.electriceyerock.com/2019/04/album-review-bad-religion-age-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bea and her Business","slug":"bea-and-her-business","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2723498007805800679"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/11/bea-and-her-business-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Beach Fossils","slug":"beach-fossils","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3969807063408222296"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3969807063408222296"],"articleUrls":["https://www.electriceyerock.com/2024/02/beach-fossils-trabendo-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Beastö Blancö","slug":"beasto-blanco","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":6,"articleIds":["5281502065722606855","3876785624305905789","5777795861814206062","4903537689648669127","829732783252837103","2669427691178328163"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3876785624305905789","829732783252837103"],"articleUrls":["https://www.electriceyerock.com/2026/09/crossbone-skully-are-condemned-to-rock.html","https://www.electriceyerock.com/2025/11/beasto-blanco-backstage-by-mill-paris.html","https://www.electriceyerock.com/2025/04/beasto-blanco-returns-to-decimate-paris.html","https://www.electriceyerock.com/2024/11/an-interview-with-beasto-blanco.html","https://www.electriceyerock.com/2024/11/beasto-blanco-elysee-montmartre-paris.html","https://www.electriceyerock.com/2017/12/the-alice-cooper-band-pre-show-party-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"BEAT","slug":"beat","aliases":["Beat"],"alternateSpellings":[],"members":["Adrian Belew","Tony Levin","Steve Vai","Danny Carey"],"formerMembers":[],"associatedActs":["King Crimson"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":["THRAK"],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"common_word","identityEvidence":["Reviewed Electric Eye musical-project identity","Reviewed Electric Eye artist relationship"],"articleCount":3,"articleIds":["2264143435206971623","2999330462767137869","5527864408487983336"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2999330462767137869"],"articleUrls":["https://www.electriceyerock.com/2026/08/a-different-beat-terry-bozzio-steps-in.html","https://www.electriceyerock.com/2026/06/beat-olympia-paris-june-10th-2026.html","https://www.electriceyerock.com/2025/12/beat-coming-to-paris-to-play-1980s-king.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Beck","slug":"beck","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2302323202018545515"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2302323202018545515"],"articleUrls":["https://www.electriceyerock.com/2019/08/beck-forest-hills-stadium-new-york-usa.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Begonia","slug":"begonia","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8559496570432014778"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8559496570432014778"],"articleUrls":["https://www.electriceyerock.com/2026/02/begonia-la-maroquinerie-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Behemoth","slug":"behemoth","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2904341958591884463","3766318427301502118"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2904341958591884463"],"articleUrls":["https://www.electriceyerock.com/2026/06/behemoth-hellfest-clisson-june-20th-2026.html","https://www.electriceyerock.com/2025/11/dimmu-borgir-behemoth-and-dark-funeral.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bernard Allison","slug":"bernard-allison","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["1680134834750455446","6112747301355228168","3965101811813495580"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3965101811813495580"],"articleUrls":["https://www.electriceyerock.com/2026/09/bernard-allison-announces-new-album.html","https://www.electriceyerock.com/2026/03/listen-to-bernard-allisons-new-single.html","https://www.electriceyerock.com/2024/02/bernard-allison-new-morning-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Between The Buried And Me","slug":"between-the-buried-and-me","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1096378904107978435"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/03/between-buried-and-me-alhambra-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Biffy Clyro","slug":"biffy-clyro","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["481478752860658954"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["481478752860658954"],"articleUrls":["https://www.electriceyerock.com/2017/07/biffy-clyro-stade-de-france-st-denis.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bikini Kill","slug":"bikini-kill","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5785867363771792939"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5785867363771792939"],"articleUrls":["https://www.electriceyerock.com/2024/06/bikini-kill-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Billie Eilish","slug":"billie-eilish","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["115981162903436435"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-billie-eilish-when-we-fall.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Billy Cobham","slug":"billy-cobham","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1437781188041145288","6192506052663391205"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/02/jazz-giant-billy-cobham-to-return-to.html","https://www.electriceyerock.com/2017/02/billy-cobham-new-morning-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Billy Corgan","slug":"billy-corgan","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["5326050843248486078","2607117859684887665","5983384587635291070"],"reviewedArticleIds":["5983384587635291070"],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/05/billy-corgan-brings-orchestral-version.html","https://www.electriceyerock.com/2025/01/the-smashing-pumkins-billy-morgan-is.html","https://www.electriceyerock.com/2024/06/the-smashing-pumpkins-accor-arena-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Billy Idol","slug":"billy-idol","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4966854854820543848"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4966854854820543848"],"articleUrls":["https://www.electriceyerock.com/2015/06/billy-idol-zenith-paris-june-22-2015.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bireli Lagrene","slug":"bireli-lagrene","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8559899497440126712","1354673036229952316"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8559899497440126712"],"articleUrls":["https://www.electriceyerock.com/2026/03/bireli-lagrene-studio-sextan-malakoff.html","https://www.electriceyerock.com/2026/03/album-review-bireli-lagrene-elegant.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Black Bomb A","slug":"black-bomb-a","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7578580521279116995"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7578580521279116995"],"articleUrls":["https://www.electriceyerock.com/2023/05/black-bomb-la-bellevilloise-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Black Flag","slug":"black-flag","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5950834077807867641","3748760141655114694"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5950834077807867641"],"articleUrls":["https://www.electriceyerock.com/2025/06/black-flag-petit-bain-paris-june-16th.html","https://www.electriceyerock.com/2025/04/black-flag-to-play-their-first-ever.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Black Indians of New Orleans","slug":"black-indians-of-new-orleans","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9218351681080916069"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9218351681080916069"],"articleUrls":["https://www.electriceyerock.com/2022/10/black-indians-of-new-orlean-musee-quai.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Black Label Society","slug":"black-label-society","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7564009698465708036","9139629339075941914"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/08/megadeth-to-headline-metal-extravaganza.html","https://www.electriceyerock.com/2026/01/zakk-wylde-brings-black-label-society.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Black Sabbath","slug":"black-sabbath","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":12,"articleIds":["5630650432348165215","1388215988215862771","7568299591520638969","8387078373366448898","4963184224119166336","5345421111066808879","7222916313010048448","1866534432851771970","4758068236306752975","4863881152478540132","544554226165231030","4571341512228743601"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4863881152478540132","544554226165231030","4571341512228743601"],"articleUrls":["https://www.electriceyerock.com/2026/09/ozzys-final-goodbye-comes-to-big-screen.html","https://www.electriceyerock.com/2026/08/glenn-hughes-retires-from-touring.html","https://www.electriceyerock.com/2025/07/fridays-playlist-rip-ozzy-osbourne.html","https://www.electriceyerock.com/2025/07/ozzy-osbourne-1948-2025.html","https://www.electriceyerock.com/2025/07/rip-ozzy.html","https://www.electriceyerock.com/2025/02/black-sabbath-reunites-again.html","https://www.electriceyerock.com/2020/08/fridays-mondays-playlist-mixing-desk.html","https://www.electriceyerock.com/2020/05/fridays-saturdays-playlist-ronnie-james.html","https://www.electriceyerock.com/2019/04/fridays-playlist-children-of-sabbath.html","https://www.electriceyerock.com/2017/02/black-sabbath-genting-arena-birmingham.html","https://www.electriceyerock.com/2016/08/black-sabbath-mohegan-sun-uncasville-ct.html","https://www.electriceyerock.com/2013/12/black-sabbath-palais-omnisport-de-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Black Spirituals","slug":"black-spirituals","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2021977598293507952"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2021977598293507952"],"articleUrls":["https://www.electriceyerock.com/2015/01/black-spirituals-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Black Stone Cherry","slug":"black-stone-cherry","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2750458705818255088"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2750458705818255088"],"articleUrls":["https://www.electriceyerock.com/2019/09/black-stone-cherry-la-seine-musicale_60.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Black Veil Brides","slug":"black-veil-brides","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8863765197304598711"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8863765197304598711"],"articleUrls":["https://www.electriceyerock.com/2023/12/black-veil-brides-la-cigale-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Blackberry Smoke","slug":"blackberry-smoke","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["8745143838040621880","1969085765949357253","3451408225231715896"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1969085765949357253","3451408225231715896"],"articleUrls":["https://www.electriceyerock.com/2024/09/an-interview-with-blackberry-smoke.html","https://www.electriceyerock.com/2024/09/blackberry-smoke-olympia-paris.html","https://www.electriceyerock.com/2023/03/blackberry-smoke-bataclan-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bleu Reine","slug":"bleu-reine","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3206103290743538464"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3206103290743538464"],"articleUrls":["https://www.electriceyerock.com/2025/09/bleu-reine-le-klub-paris-september-6th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Block of Flats","slug":"block-of-flats","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1113238011872166550"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1113238011872166550"],"articleUrls":["https://www.electriceyerock.com/2025/11/block-of-flats-la-cigale-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Blood Ceremony","slug":"blood-ceremony","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1041825174792821552","192755812255193050"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["192755812255193050"],"articleUrls":["https://www.electriceyerock.com/2016/04/blood-ceremony-backstage-by-mill-paris.html","https://www.electriceyerock.com/2014/05/bloor-ceremony-batofar-paris-may-7-2014.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bloodshot Bill","slug":"bloodshot-bill","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["443471037155040072"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["443471037155040072"],"articleUrls":["https://www.electriceyerock.com/2025/05/bloodshot-bill-trabendo-paris-may-30th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bloodywood","slug":"bloodywood","aliases":["BloodyWood"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8876152948080053356","399488667101436891"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8876152948080053356","399488667101436891"],"articleUrls":["https://www.electriceyerock.com/2026/06/bloodywood-hellfest-clisson-june-19th.html","https://www.electriceyerock.com/2025/11/bloodywood-olympia-paris-november-17th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Blot","slug":"blot","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7970037456850458617"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7970037456850458617"],"articleUrls":["https://www.electriceyerock.com/2025/10/blot-trabendo-paris-october-8th-2025.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Blue Öyster Cult","slug":"blue-oyster-cult","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["5300941966862263571","6971984853203866962","6247638511224858397"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5300941966862263571","6247638511224858397"],"articleUrls":["https://www.electriceyerock.com/2025/06/blue-oyster-cult-lolympia-paris-june.html","https://www.electriceyerock.com/2025/01/blue-oyster-cult-to-return-to-olympia.html","https://www.electriceyerock.com/2022/10/blue-oyster-cult-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Blues Pills","slug":"blues-pills","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6606621953235366379","4787891860528840366","6196244850208080921"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4787891860528840366"],"articleUrls":["https://www.electriceyerock.com/2026/09/swedish-rock-invasion-hits-paris-with.html","https://www.electriceyerock.com/2026/04/blues-pills-bataclan-paris-april-3rd.html","https://www.electriceyerock.com/2025/11/dewolff-and-blues-pills-unite-for.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bob Dylan","slug":"bob-dylan","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["8240295387377360011","8791535985505091406","4030177600895368052","4731229946716403831","4497790897886174957"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8240295387377360011","4030177600895368052","4731229946716403831","4497790897886174957"],"articleUrls":["https://www.electriceyerock.com/2024/10/bob-dylan-la-seine-musicale-paris.html","https://www.electriceyerock.com/2019/05/fridays-playlists-inspired-by-dylan.html","https://www.electriceyerock.com/2019/04/bob-dylan-grand-rex-paris-april-13th.html","https://www.electriceyerock.com/2017/04/bob-dylan-la-seine-musicale-boulogne.html","https://www.electriceyerock.com/2017/04/bob-dylan-le-zenith-paris-april-20th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bob Mould","slug":"bob-mould","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6465381608625299887","6544035241832944865"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6544035241832944865"],"articleUrls":["https://www.electriceyerock.com/2026/01/bob-mould-and-sugar-expand-reunion-tour.html","https://www.electriceyerock.com/2025/11/bob-mould-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bokassa","slug":"bokassa","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7986432147211980371"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7986432147211980371"],"articleUrls":["https://www.electriceyerock.com/2026/05/bokassa-elysee-montmartre-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bones","slug":"bones","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6879640316455224152"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6879640316455224152"],"articleUrls":["https://www.electriceyerock.com/2025/04/bones-accor-arena-paris-april-2nd-2025.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bones Owens","slug":"bones-owens","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7914085451853545120"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7914085451853545120"],"articleUrls":["https://www.electriceyerock.com/2024/09/bones-owens-lolympia-paris-september.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bootsy Collins","slug":"bootsy-collins","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["5273834267936019377","4379148512202738137","6528895824111629194"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6528895824111629194"],"articleUrls":["https://www.electriceyerock.com/2025/04/album-review-bootsy-collins-album-of.html","https://www.electriceyerock.com/2020/10/fridays-mondays-playlist-bootsy-collins.html","https://www.electriceyerock.com/2014/02/blog-post.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bowling For Soup","slug":"bowling-for-soup","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2709123414571974232"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2709123414571974232"],"articleUrls":["https://www.electriceyerock.com/2026/08/bowling-for-soup-capital-one-city-parks.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Brandi Carlile","slug":"brandi-carlile","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["5253208281588479212","2046079333934831888","3087016823383713061","4773460103951308219"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2046079333934831888"],"articleUrls":["https://www.electriceyerock.com/2025/10/brandi-carlile-will-return-to-paris.html","https://www.electriceyerock.com/2025/07/brandi-carlile-le-trianon-paris-july.html","https://www.electriceyerock.com/2025/04/album-review-elton-john-brandi-carlile.html","https://www.electriceyerock.com/2025/02/brandi-carlile-announces-first-ever.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Brant Bjork Trio","slug":"brant-bjork-trio","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1620274366805823043"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1620274366805823043"],"articleUrls":["https://www.electriceyerock.com/2025/10/brant-bjork-trio-cafe-de-la-danse-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Breaking Benjamin","slug":"breaking-benjamin","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2129094827090758109"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2129094827090758109"],"articleUrls":["https://www.electriceyerock.com/2026/06/breaking-benjamin-hellfest-clisson-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bring Me The Horizon","slug":"bring-me-the-horizon","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5155204536125239764"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5155204536125239764"],"articleUrls":["https://www.electriceyerock.com/2023/06/bring-me-horizon-accor-arena-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Brooklyn Funk Essentials","slug":"brooklyn-funk-essentials","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["706445671667261937"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["706445671667261937"],"articleUrls":["https://www.electriceyerock.com/2025/10/brooklyn-funk-essentials-new-morning.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bruce Hornsby","slug":"bruce-hornsby","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1181867464972508488"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/04/album-review-bruce-hornsby-absolute-zero.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bruce Springsteen","slug":"bruce-springsteen","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["The E Street Band"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship","Reviewed Electric Eye artist identity/genre"],"articleCount":6,"articleIds":["3136069004766290320","2894364394187213454","7323992045549971133","8744441217617196842","7989250609829182065","8672705244779602880"],"reviewedArticleIds":["8744441217617196842"],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/bruce-springsteen-announces.html","https://www.electriceyerock.com/2026/09/fender-celebrates-75-years-of.html","https://www.electriceyerock.com/2025/04/bruce-springsteen-to-finally-release.html","https://www.electriceyerock.com/2023/05/bruce-springsteen-and-e-street-band-la.html","https://www.electriceyerock.com/2019/06/album-review-bruce-springsteen-western.html","https://www.electriceyerock.com/2012/07/bruce-springsteen-e-street-band.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bruce Springsteen and The E Street Band","slug":"bruce-springsteen-and-the-e-street-band","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8672705244779602880"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2012/07/bruce-springsteen-e-street-band.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Brujeria","slug":"brujeria","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["975540393212181375"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["975540393212181375"],"articleUrls":["https://www.electriceyerock.com/2025/02/brujeria-tattoo-planetarium-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bryan Adams","slug":"bryan-adams","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["59745636576311154","7421370916778773225","2523809035045593189","4519052141104891457"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7421370916778773225","2523809035045593189"],"articleUrls":["https://www.electriceyerock.com/2026/02/bryan-adams-returns-to-paris-at-end-of.html","https://www.electriceyerock.com/2024/09/bryan-adams-le-zenith-paris-september.html","https://www.electriceyerock.com/2022/12/bryan-adams-palais-des-sports-paris.html","https://www.electriceyerock.com/2019/03/album-review-bryan-adams-shine-light.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Burning Rain","slug":"burning-rain","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6695241616470365112"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/04/album-review-burning-rain-face-music.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Bury Tomorrow","slug":"bury-tomorrow","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5593179736102839950"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5593179736102839950"],"articleUrls":["https://www.electriceyerock.com/2026/01/bury-tomorrow-le-zenith-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cage the Elephant","slug":"cage-the-elephant","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":7,"articleIds":["8916901328446363677","3911838259000339975","4800766222480941620","40992249004372725","4904494636141533347","5957855223167391431","8630364014249013251"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4800766222480941620","4904494636141533347","5957855223167391431","8630364014249013251"],"articleUrls":["https://www.electriceyerock.com/2026/09/cage-elephant-announce-2027-paris-show.html","https://www.electriceyerock.com/2026/07/cage-elephant-head-for-beaches-in.html","https://www.electriceyerock.com/2025/02/cage-elephant-at-le-zenith-paris.html","https://www.electriceyerock.com/2025/02/cage-elephant-brings-neon-pill-to-le.html","https://www.electriceyerock.com/2020/02/cage-elephant-olympia-paris-february.html","https://www.electriceyerock.com/2019/08/cage-elephant-forest-hills-stadium-new.html","https://www.electriceyerock.com/2017/10/cage-elephant-u-arena-nanterre-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Candlemass","slug":"candlemass","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5128743199854758234"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/02/album-review-candlemass-door-to-doom.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cannibal Corpse","slug":"cannibal-corpse","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":"28692971","appleIdentityConfidence":"HIGH","ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6167876746069636348"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6167876746069636348"],"articleUrls":["https://www.electriceyerock.com/2023/03/cannibal-corpse-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Carcass","slug":"carcass","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["2737668372081751484","3271929683402210299","7260977990000463664"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2737668372081751484","7260977990000463664"],"articleUrls":["https://www.electriceyerock.com/2026/03/carcass-le-zenith-paris-march-24th-2026.html","https://www.electriceyerock.com/2025/09/extreme-metal-summit-at-le-zenith-in.html","https://www.electriceyerock.com/2025/02/carcass-tattoo-planetarium-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Carissa Johnson","slug":"carissa-johnson","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7949867107416495753"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7949867107416495753"],"articleUrls":["https://www.electriceyerock.com/2023/04/carissa-johnson-trabendo-paris-april.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cavalera","slug":"cavalera","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4824964011678406265"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/11/attila-csihar-iggor-cavalera-mains.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Celebrating David Bowie","slug":"celebrating-david-bowie","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2499443098088017948"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2499443098088017948"],"articleUrls":["https://www.electriceyerock.com/2018/01/celebrating-david-bowie-salle-pleyel.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Charley Crockett","slug":"charley-crockett","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2025482272766489124"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2025482272766489124"],"articleUrls":["https://www.electriceyerock.com/2023/09/charley-crockett-cafe-de-la-danse-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Charli XCX","slug":"charli-xcx","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2034642741087801407","4204938065395544704"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4204938065395544704"],"articleUrls":["https://www.electriceyerock.com/2026/09/charli-xcx-brings-music-fashion-film.html","https://www.electriceyerock.com/2015/02/charli-xcx-trabendo-paris-february-19th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Che Arthur","slug":"che-arthur","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["72279982207830716"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["72279982207830716"],"articleUrls":["https://www.electriceyerock.com/2025/11/che-arthur-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Chicago Blues Festival Tour feat. Selwyn Birchwood \u0026 Carly Harvey","slug":"chicago-blues-festival-tour-feat-selwyn-birchwood-carly-harvey","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2056876380820259209"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/12/chicago-blues-festival-tour-feat-selwyn.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Children OF Bodom","slug":"children-of-bodom","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6915152876732115589"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-children-of-bodom-hexed.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Chloe Foy","slug":"chloe-foy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2319077796172309009"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2319077796172309009"],"articleUrls":["https://www.electriceyerock.com/2021/12/chloe-foy-olympia-paris-december-8th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Christone \"Kingfish\" Ingram","slug":"christone-kingfish-ingram","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1363660358379880172","6029171848497703138"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1363660358379880172"],"articleUrls":["https://www.electriceyerock.com/2025/11/christone-kingfish-ingram-la-cigale.html","https://www.electriceyerock.com/2025/04/christone-kingfish-ingram-returns-to.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cinder Well","slug":"cinder-well","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["719404883201513988"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["719404883201513988"],"articleUrls":["https://www.electriceyerock.com/2025/09/cinder-well-le-klub-paris-september-6th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cinematic Orchestra","slug":"cinematic-orchestra","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["504148165823643927"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-cinematic-orchestra-to.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":".clipping","slug":"clipping","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3901524841435204190"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-clipping-dead-channel-sky.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Clive Carroll","slug":"clive-carroll","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4481395039845742826"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4481395039845742826"],"articleUrls":["https://www.electriceyerock.com/2024/01/clive-carroll-olympia-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Clutch","slug":"clutch","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4904889313426705114","1825092178414832002"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1825092178414832002"],"articleUrls":["https://www.electriceyerock.com/2026/08/listen-to-new-clutch-single-here.html","https://www.electriceyerock.com/2026/05/clutch-elysee-montmartre-paris-may-31st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"CocoRosie","slug":"cocorosie","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4975386882606606603","7307363047539244737"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4975386882606606603"],"articleUrls":["https://www.electriceyerock.com/2025/05/cocorosie-le-trianon-paris-may-19th-2025.html","https://www.electriceyerock.com/2025/05/cocorosie-set-to-get-weird-at-le-trianon.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Coheed and Cambria","slug":"coheed-and-cambria","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2502585617812432653"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/10/coheed-and-cambria-alhambra-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Colin Lynch","slug":"colin-lynch","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6945931090471466444"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6945931090471466444"],"articleUrls":["https://www.electriceyerock.com/2026/09/colin-lynch-le-trianon-paris-september.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Comic-Con","slug":"comic-con","aliases":["Comic Con"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["7334582419391394523","7654185304753227868","5131465074920056588"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7334582419391394523","7654185304753227868","5131465074920056588"],"articleUrls":["https://www.electriceyerock.com/2025/04/comic-con-france-2025.html","https://www.electriceyerock.com/2024/03/comic-con-france-2024.html","https://www.electriceyerock.com/2019/10/comic-con-paris-2019.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Conquer Divide","slug":"conquer-divide","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1229015648892391316"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1229015648892391316"],"articleUrls":["https://www.electriceyerock.com/2025/01/conquer-divide-les-etoiles-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Convention","slug":"convention","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1873072782694013076","8072057726927151075"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/01/mondial-du-tatouage-grande-halle-de-la.html","https://www.electriceyerock.com/2025/02/mondial-du-tatouage-grande-halle-de-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Coroner","slug":"coroner","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1646207549918916486","3265522625659533761"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1646207549918916486"],"articleUrls":["https://www.electriceyerock.com/2026/09/coroner-la-machine-du-moulin-rouge.html","https://www.electriceyerock.com/2026/03/coroner-returns-to-paris-after-three.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Corrosion of Conformity","slug":"corrosion-of-conformity","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["3480057138211758934","8021369963478338564","1117229822727613415"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3480057138211758934"],"articleUrls":["https://www.electriceyerock.com/2026/06/corrosion-of-conformity-hellfest.html","https://www.electriceyerock.com/2025/01/corrosion-of-conformity-start-recording.html","https://www.electriceyerock.com/2023/05/corrosion-of-conformity-petit-bain.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cory Seznec","slug":"cory-seznec","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5804396217427380495"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5804396217427380495"],"articleUrls":["https://www.electriceyerock.com/2023/01/cory-seznec-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Courte Grill \u0026 the Buffalo Pailles","slug":"courte-grill-the-buffalo-pailles","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5701713052885012074"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2024/04/courte-grill-buffalo-pailles-sub-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Creatures","slug":"creatures","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5061881787398756719"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5061881787398756719"],"articleUrls":["https://www.electriceyerock.com/2019/06/creatures-point-ephemere-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Crimson ProjeKct","slug":"crimson-projekct","aliases":[],"alternateSpellings":[],"members":["Adrian Belew","Pat Mastelotto"],"formerMembers":[],"associatedActs":["King Crimson"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["3858850949908193385","4822065064987851525"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/stick-mens-new-album-comes-out-today.html","https://www.electriceyerock.com/2014/03/crimson-projekct-trabendo-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Crowbar","slug":"crowbar","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4650968894166768479"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4650968894166768479"],"articleUrls":["https://www.electriceyerock.com/2023/05/crowbar-la-bellevilloise-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cryptodira","slug":"cryptodira","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6286909763875791555"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6286909763875791555"],"articleUrls":["https://www.electriceyerock.com/2023/03/cryptodira-alhambra-paris-march-17th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cryptopsy","slug":"cryptopsy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["858486041740372641","4572777260125664152"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4572777260125664152"],"articleUrls":["https://www.electriceyerock.com/2025/08/cryptopsy-to-celebrate-30-years-of-none.html","https://www.electriceyerock.com/2025/06/cryptopsy-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cuckoolander","slug":"cuckoolander","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1630598143205036068"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1630598143205036068"],"articleUrls":["https://www.electriceyerock.com/2015/02/cuckoolander-trabendo-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cymande","slug":"cymande","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["7041251793221313797","7368685187672973738","3383413106058832702","406751059383179014"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7041251793221313797","406751059383179014"],"articleUrls":["https://www.electriceyerock.com/2025/10/cymande-la-cigale-paris-october-14th.html","https://www.electriceyerock.com/2025/02/cymande-to-return-to-paris-in-october.html","https://www.electriceyerock.com/2025/01/album-review-cymande-renascence.html","https://www.electriceyerock.com/2024/04/cymande-le-trianon-paris-april-17th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Cyndi Lauper","slug":"cyndi-lauper","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6079334912705978833"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6079334912705978833"],"articleUrls":["https://www.electriceyerock.com/2025/02/cyndi-lauper-accor-arena-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"D-A-D","slug":"d-a-d","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["2814202681200089031","294511058484276747","2870574629477136077"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2814202681200089031","2870574629477136077"],"articleUrls":["https://www.electriceyerock.com/2026/01/d-d-le-forum-vaureal-january-22nd-2026.html","https://www.electriceyerock.com/2025/08/d-d-to-return-to-paris-area-in-new-year.html","https://www.electriceyerock.com/2019/11/d-d-petit-bain-paris-november-24th-2019.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Danko Jones","slug":"danko-jones","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2194725347003117361","4467201683487046493"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4467201683487046493"],"articleUrls":["https://www.electriceyerock.com/2025/03/danko-jones-announces-new-paris-date.html","https://www.electriceyerock.com/2023/12/danko-jones-osullivans-backstage-by.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Danny Elfman","slug":"danny-elfman","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["632070197938228536"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["632070197938228536"],"articleUrls":["https://www.electriceyerock.com/2017/10/danny-elfman-palais-des-congres-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dark Funeral","slug":"dark-funeral","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["3766318427301502118","5777933493917272904","8829256404707541923"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5777933493917272904","8829256404707541923"],"articleUrls":["https://www.electriceyerock.com/2025/11/dimmu-borgir-behemoth-and-dark-funeral.html","https://www.electriceyerock.com/2025/01/dark-funeral-la-machine-du-moulin-rouge.html","https://www.electriceyerock.com/2023/03/dark-funeral-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dark Star Orchestra","slug":"dark-star-orchestra","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8632396617784905102"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8632396617784905102"],"articleUrls":["https://www.electriceyerock.com/2024/09/dark-star-orchestra-la-cigale-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dark Tranquillity","slug":"dark-tranquillity","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7145103117174392043"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/05/dark-tranquillity-return-to-paris-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dätcha Mandala","slug":"datcha-mandala","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7817615503464698145"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7817615503464698145"],"articleUrls":["https://www.electriceyerock.com/2025/11/datcha-mandala-backstage-by-mill-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"David Coverdale","slug":"david-coverdale","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7270558162310791053"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/11/fare-thee-well-mr-coverdale.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"David Duchovny","slug":"david-duchovny","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6892297334650484305"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/06/david-duchovny-returns-to-paris-this.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"David Gilmour","slug":"david-gilmour","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Pink Floyd"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["955945727115433257","6164479284395398690"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6164479284395398690"],"articleUrls":["https://www.electriceyerock.com/2026/08/ex-acdc-drummer-chris-slade-retires.html","https://www.electriceyerock.com/2016/07/david-gilmour-chateau-de-chantilly_16.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"David Vincent","slug":"david-vincent","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Morbid Angel","I Am Morbid","Terrorizer","Vltimas"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["5000929518503021410","6171744279621653866"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/morbidfest-2026-line-up-announced.html","https://www.electriceyerock.com/2025/11/an-interview-with-david-vincent-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"De La Soul","slug":"de-la-soul","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3581394324869380651"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3581394324869380651"],"articleUrls":["https://www.electriceyerock.com/2019/05/de-la-soul-accorhotels-arena-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dead Can Dance","slug":"dead-can-dance","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3842459651676307353"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3842459651676307353"],"articleUrls":["https://www.electriceyerock.com/2019/05/dead-can-dance-le-grand-rex-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Deafheaven","slug":"deafheaven","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7073369711015231445","5347632791659385100"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5347632791659385100"],"articleUrls":["https://www.electriceyerock.com/2025/01/listen-to-new-deafheaven-song-and-pre.html","https://www.electriceyerock.com/2022/09/deafheaven-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Decapitated","slug":"decapitated","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5167386285647957729"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5167386285647957729"],"articleUrls":["https://www.electriceyerock.com/2025/06/decapitated-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Deep Purple","slug":"deep-purple","aliases":[],"alternateSpellings":[],"members":["Simon McBride"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":4,"articleIds":["4055042564446279788","1388215988215862771","2950416177840983586","4378426236043195186"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2950416177840983586","4378426236043195186"],"articleUrls":["https://www.electriceyerock.com/2026/09/deep-purple-bring-splat-tour-to-paris.html","https://www.electriceyerock.com/2026/08/glenn-hughes-retires-from-touring.html","https://www.electriceyerock.com/2026/06/deep-purple-hellfest-clisson-june-18th.html","https://www.electriceyerock.com/2017/06/deep-purple-accorhotels-arena-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"DEGEYTER","slug":"degeyter","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4374364737221954918"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4374364737221954918"],"articleUrls":["https://www.electriceyerock.com/2023/04/degeyter-petit-bain-paris-april-7th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Deicide","slug":"deicide","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3623628330413719749"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3623628330413719749"],"articleUrls":["https://www.electriceyerock.com/2026/06/deicide-hellfest-clisson-june-20th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Del Amitri","slug":"del-amitri","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5652585705707765034"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5652585705707765034"],"articleUrls":["https://www.electriceyerock.com/2024/04/del-amitri-zenith-paris-april-18th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Delain","slug":"delain","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5762690847680135502"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5762690847680135502"],"articleUrls":["https://www.electriceyerock.com/2019/12/delain-cabaret-sauvage-paris-december.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Delicate Steve","slug":"delicate-steve","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3913425854596095923"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-delicate-steve-til-i-burn.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Delta Goodrem","slug":"delta-goodrem","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3343117984807132636","2183543489205989108"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2183543489205989108"],"articleUrls":["https://www.electriceyerock.com/2026/07/delta-goodrem-announces-return-to-paris.html","https://www.electriceyerock.com/2026/06/delta-goodrem-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Depeche Mode","slug":"depeche-mode","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3165181858291854307"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3165181858291854307"],"articleUrls":["https://www.electriceyerock.com/2023/06/depeche-mode-stade-de-france-saint.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Devah","slug":"devah","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7486712844485156493"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7486712844485156493"],"articleUrls":["https://www.electriceyerock.com/2026/09/devah-le-klub-paris-september-3rd-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Devangelic","slug":"devangelic","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5234764930530361699"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5234764930530361699"],"articleUrls":["https://www.electriceyerock.com/2026/06/devangelic-hellfest-clisson-june-18th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Devin Townsend","slug":"devin-townsend","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["6145619556093052519","150769755967044827","7999121479596314204","2042728165980252837","7723430518935390188"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6145619556093052519","7999121479596314204","2042728165980252837"],"articleUrls":["https://www.electriceyerock.com/2026/09/devin-townsend-bataclan-paris-september.html","https://www.electriceyerock.com/2026/05/devin-townsend-announces-solo-tour.html","https://www.electriceyerock.com/2023/03/devin-townsend-olympia-paris-march-26th.html","https://www.electriceyerock.com/2019/11/devin-townsend-salle-pleyel-paris.html","https://www.electriceyerock.com/2019/03/album-review-devin-townsend-empath.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dewolff","slug":"dewolff","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["34011333159717618","6196244850208080921"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["34011333159717618"],"articleUrls":["https://www.electriceyerock.com/2026/04/dewolff-bataclan-paris-april-3rd-2026.html","https://www.electriceyerock.com/2025/11/dewolff-and-blues-pills-unite-for.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dhani Harrison","slug":"dhani-harrison","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2826735802637004791"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2826735802637004791"],"articleUrls":["https://www.electriceyerock.com/2024/10/dhani-harrison-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dido","slug":"dido","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5297951727530854608"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-dido-still-on-my-mind.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Die Antwoord","slug":"die-antwoord","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4545434558775355439"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4545434558775355439"],"articleUrls":["https://www.electriceyerock.com/2024/12/die-antwoord-olympia-paris-december.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dimmu Borgir","slug":"dimmu-borgir","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3766318427301502118"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/11/dimmu-borgir-behemoth-and-dark-funeral.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dinosaur Jr.","slug":"dinosaur-jr","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9058193577585292139"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9058193577585292139"],"articleUrls":["https://www.electriceyerock.com/2022/10/dinosaur-jr-trabendo-paris-october-22nd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Disciples of Soul","slug":"disciples-of-soul","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Little Steven"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["1774357647680434185","9137332108222921138"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-little-steven-disciples-of.html","https://www.electriceyerock.com/2017/06/little-steven-disciples-of-soul-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Disembodied Tyrant","slug":"disembodied-tyrant","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["940919119648752131"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["940919119648752131"],"articleUrls":["https://www.electriceyerock.com/2026/09/disembodied-tyrant-la-machine-du-moulin.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"DITZ","slug":"ditz","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4038703434739733446","1446280314335716464"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4038703434739733446"],"articleUrls":["https://www.electriceyerock.com/2025/11/ditz-elysee-montmartre-paris-november.html","https://www.electriceyerock.com/2025/03/ditz-returns-to-paris-in-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Divine Comedy","slug":"divine-comedy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8043852669438250172"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/05/neil-hannon-is-bringing-divine-comedy.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"DJ Ewook","slug":"dj-ewook","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7445774468092695375"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7445774468092695375"],"articleUrls":["https://www.electriceyerock.com/2026/05/dj-ewook-bataclan-paris-may-13th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"DJ Premier","slug":"dj-premier","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1759996392089228654"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1759996392089228654"],"articleUrls":["https://www.electriceyerock.com/2019/05/dj-premier-accorhotels-arena-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dog Eat Dog","slug":"dog-eat-dog","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8761599381697748759"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8761599381697748759"],"articleUrls":["https://www.electriceyerock.com/2024/10/dog-eat-dog-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dolly Parton","slug":"dolly-parton","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4579274501673632187"],"reviewedArticleIds":["4579274501673632187"],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/08/fridays-playlist-dolly-rocks.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dopelord","slug":"dopelord","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4317221484861879576","5758447714051230467"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5758447714051230467"],"articleUrls":["https://www.electriceyerock.com/2026/04/monolord-and-dopelord-double-down-on.html","https://www.electriceyerock.com/2026/01/dopelord-tattoo-planetarium-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Doro","slug":"doro","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3250417095130256010"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3250417095130256010"],"articleUrls":["https://www.electriceyerock.com/2024/10/doro-zenith-paris-october-2nd-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Down","slug":"down","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"common_word","identityEvidence":["Reviewed Electric Eye artist identity"],"articleCount":1,"articleIds":["6082966285672740531"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6082966285672740531"],"articleUrls":["https://www.electriceyerock.com/2026/06/down-hellfest-clisson-june-21st-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dream State","slug":"dream-state","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8073185676126399494"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8073185676126399494"],"articleUrls":["https://www.electriceyerock.com/2026/05/dream-state-la-maroquinerie-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dream Theater","slug":"dream-theater","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3174389731558325497","4475232726205874512"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/02/album-review-dream-theater-parasomnia.html","https://www.electriceyerock.com/2019/03/album-review-dream-theater-distance.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Drink The Sea","slug":"drink-the-sea","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["265859208258670772","8939782231759089065","5273758839537954875","627495749006323358","6334822891227587739"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5273758839537954875"],"articleUrls":["https://www.electriceyerock.com/2026/07/drink-sea-share-first-singles-from.html","https://www.electriceyerock.com/2026/06/alt-rock-supergroup-drink-sea-announce.html","https://www.electriceyerock.com/2025/12/drink-sea-la-maroquinerie-paris.html","https://www.electriceyerock.com/2025/12/a-conversation-with-drink-sea.html","https://www.electriceyerock.com/2025/09/a-double-dose-of-alain-johannes-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Drive-By Truckers","slug":"drive-by-truckers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["769330683119258944","1060055625102287633"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1060055625102287633"],"articleUrls":["https://www.electriceyerock.com/2025/01/patterson-hood-exploding-trees-and.html","https://www.electriceyerock.com/2022/06/drive-by-truckers-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Duff McKagan","slug":"duff-mckagan","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["5345421111066808879","4055493161722057770","8593241868697225527","2958407368482379540"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4055493161722057770","8593241868697225527"],"articleUrls":["https://www.electriceyerock.com/2025/02/black-sabbath-reunites-again.html","https://www.electriceyerock.com/2024/10/duff-mckagan-le-trianon-paris-october.html","https://www.electriceyerock.com/2019/09/duff-mckagan-shooter-jenning-le.html","https://www.electriceyerock.com/2019/06/album-review-duff-mckagan-tenderness.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Durand Jones","slug":"durand-jones","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["7438542950402427474","1408674116875836429","2096320139987848639","2527199491915687504"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2096320139987848639"],"articleUrls":["https://www.electriceyerock.com/2025/05/durand-jones-indications-return-to.html","https://www.electriceyerock.com/2025/03/durand-jones-indications-return-to.html","https://www.electriceyerock.com/2023/08/durand-jones-les-etoiles-paris-august.html","https://www.electriceyerock.com/2019/10/durand-jones-indications-le-trabendo.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Durand Jones \u0026 the Indications","slug":"durand-jones-the-indications","aliases":[],"alternateSpellings":[],"members":["Durand Jones"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":5,"articleIds":["1309821402955055252","7438542950402427474","1408674116875836429","2527199491915687504","6559716912368083637"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/02/durand-jones-indications-le-trianon.html","https://www.electriceyerock.com/2025/05/durand-jones-indications-return-to.html","https://www.electriceyerock.com/2025/03/durand-jones-indications-return-to.html","https://www.electriceyerock.com/2019/10/durand-jones-indications-le-trabendo.html","https://www.electriceyerock.com/2019/03/album-review-durand-jones-indications.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dylan Leblanc","slug":"dylan-leblanc","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3177921619052116411"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3177921619052116411"],"articleUrls":["https://www.electriceyerock.com/2022/06/dylan-leblanc-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Dylan Triplett","slug":"dylan-triplett","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6538612666342685969"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6538612666342685969"],"articleUrls":["https://www.electriceyerock.com/2025/11/dylan-triplett-la-cigale-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"E-L-R","slug":"e-l-r","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8054991678542438765"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8054991678542438765"],"articleUrls":["https://www.electriceyerock.com/2022/03/e-l-r-nouveau-casino-paris-march-2nd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Eagle Eye Cherry","slug":"eagle-eye-cherry","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1961850493233925967","4340708392117485978"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1961850493233925967","4340708392117485978"],"articleUrls":["https://www.electriceyerock.com/2024/01/eagle-eye-cherry-la-cigale-paris.html","https://www.electriceyerock.com/2023/02/eagle-eye-cherry-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Earl Sweatshirt and Mike","slug":"earl-sweatshirt-and-mike","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["240477900134663706"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/earl-sweatshirt-and-mike-elysee.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Earth","slug":"earth","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2898057220368255033"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2898057220368255033"],"articleUrls":["https://www.electriceyerock.com/2015/01/earth-la-maroquinerie-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"EarthMotion","slug":"earthmotion","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1019683182430558322"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1019683182430558322"],"articleUrls":["https://www.electriceyerock.com/2026/04/earth-motion-alhambra-paris-april-22nd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ebba Åsman","slug":"ebba-asman","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1201090328962837744"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-ebba-asman-when-you-know.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ed Harcourt","slug":"ed-harcourt","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6925567955227172518"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6925567955227172518"],"articleUrls":["https://www.electriceyerock.com/2026/09/ed-harcourt-trabendo-paris-september.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Edge of Paradise","slug":"edge-of-paradise","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6960489523136124307"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6960489523136124307"],"articleUrls":["https://www.electriceyerock.com/2024/09/edge-of-paradise-la-machine-du-moulin.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"EERA","slug":"eera","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3002692824821757070"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3002692824821757070"],"articleUrls":["https://www.electriceyerock.com/2025/11/eera-alhambra-paris-november-15th-2025.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Eivør","slug":"eiv-r","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["660445532304859366","3779283743162007798"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["660445532304859366"],"articleUrls":["https://www.electriceyerock.com/2025/09/eivr-casino-de-paris-september-28th-2025.html","https://www.electriceyerock.com/2025/09/eivr-returns-to-paris-with-asgeir.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Electric Callboy","slug":"electric-callboy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3285987327950578354"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3285987327950578354"],"articleUrls":["https://www.electriceyerock.com/2026/01/electric-callboy-le-zenith-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Electric Jaguar Baby","slug":"electric-jaguar-baby","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6407726449892342563"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6407726449892342563"],"articleUrls":["https://www.electriceyerock.com/2025/10/electric-jaguar-baby-cafe-de-la-danse.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Elegant Weapons","slug":"elegant-weapons","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4255695183800734264"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4255695183800734264"],"articleUrls":["https://www.electriceyerock.com/2023/06/elegant-weapons-alhambra-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Elliott Murphy","slug":"elliott-murphy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8521865801287487674","4207284290080956668"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4207284290080956668"],"articleUrls":["https://www.electriceyerock.com/2025/11/elliott-murphy-celebrates-his-birthday.html","https://www.electriceyerock.com/2025/05/elliott-murphy-gibert-disc-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Elton John \u0026 Brandi Carlile","slug":"elton-john-brandi-carlile","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3087016823383713061"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/04/album-review-elton-john-brandi-carlile.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Eluveitie","slug":"eluveitie","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3997085871644252169"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3997085871644252169"],"articleUrls":["https://www.electriceyerock.com/2019/12/eluveitie-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Elyose","slug":"elyose","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4408248058108102543"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4408248058108102543"],"articleUrls":["https://www.electriceyerock.com/2025/01/elyose-la-machine-du-moulin-rouge-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Em Beihold","slug":"em-beihold","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3174929647716353622"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3174929647716353622"],"articleUrls":["https://www.electriceyerock.com/2026/05/em-beihold-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Enhancer","slug":"enhancer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["424283901931718208"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["424283901931718208"],"articleUrls":["https://www.electriceyerock.com/2026/06/enhancer-hellfest-clisson-june-20th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Epica","slug":"epica","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4047092741019734332","7969181393894486937"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7969181393894486937"],"articleUrls":["https://www.electriceyerock.com/2025/02/epica-and-amaranthe-co-headlining-tour.html","https://www.electriceyerock.com/2023/05/epica-stade-de-france-saint-denis-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Eric Clapton","slug":"eric-clapton","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":13,"articleIds":["6685372077905901333","6241465018394648188","5219093234440112331","5252192306441347807","4868829360120189881","7989545750155558787","7499260740496628830","1988428375764235494","5232616791650033278","2438256936409907234","2390240941853052409","4842623793717574221","7829326842414138496"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5252192306441347807","4868829360120189881","7989545750155558787"],"articleUrls":["https://www.electriceyerock.com/2026/09/eric-claptons-crossroads-guitar.html","https://www.electriceyerock.com/2026/08/eric-clapton-recreates-his-most-iconic.html","https://www.electriceyerock.com/2026/02/christies-auctions-jim-irsay-collection.html","https://www.electriceyerock.com/2025/05/eric-clapton-accor-arena-paris-may-31st.html","https://www.electriceyerock.com/2024/05/eric-clapton-accor-arena-paris-may-27th.html","https://www.electriceyerock.com/2024/05/eric-clapton-accor-arena-paris-may-26th.html","https://www.electriceyerock.com/2023/01/rip-jeff-beck.html","https://www.electriceyerock.com/2021/11/fridays-mondays-playlist-george.html","https://www.electriceyerock.com/2021/10/fridays-playlist-mixing-desk-hero-tom.html","https://www.electriceyerock.com/2020/03/fridays-playlist-eric-clapton-sessions.html","https://www.electriceyerock.com/2020/02/fridays-playlist-awesome-guitar-solos.html","https://www.electriceyerock.com/2020/01/fridays-playlist-layla-and-assorted.html","https://www.electriceyerock.com/2019/08/play-it-loud-metropolitan-museum-of-art.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Eric Johnson","slug":"eric-johnson","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4109388515636342550","862635546861226628"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4109388515636342550"],"articleUrls":["https://www.electriceyerock.com/2026/07/eric-johnson-la-machine-du-moulin-rouge.html","https://www.electriceyerock.com/2026/06/eric-johnson-to-shred-in-paris-in-july.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Erica Manzoli","slug":"erica-manzoli","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["831724828724468491"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["831724828724468491"],"articleUrls":["https://www.electriceyerock.com/2026/05/erica-manzoli-la-machine-du-moulin.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ethel Cain","slug":"ethel-cain","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6319825604469575302"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-ethel-cain-perverts.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Europe","slug":"europe","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7366548987964910900","7531976867235503927"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7531976867235503927"],"articleUrls":["https://www.electriceyerock.com/2025/11/europe-to-celebrate-40-years-of-final.html","https://www.electriceyerock.com/2023/10/europe-salle-pleyel-paris-october-14th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Evan Honer","slug":"evan-honer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5006777588254959288","4122957464807603373"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5006777588254959288"],"articleUrls":["https://www.electriceyerock.com/2026/01/evan-honer-la-maroquinerie-paris.html","https://www.electriceyerock.com/2025/06/michael-marcagi-midwest-kid-in-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ex Deo","slug":"ex-deo","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5458530513417922811"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5458530513417922811"],"articleUrls":["https://www.electriceyerock.com/2025/01/ex-deo-la-machine-du-moulin-rouge-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ex Hex","slug":"ex-hex","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7425591982352858220"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/wait-what-year-is-this-ex-hex-are-three.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Exhibit","slug":"exhibit","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":7,"articleIds":["1487827650377782818","37726129496199704","9218351681080916069","5956057993592769065","8936115794068836505","7829326842414138496","6738311452493419943"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2024/07/metal-diabolus-in-musica.html","https://www.electriceyerock.com/2024/05/roger-dean-artwork-of-yes-salle-pleyel.html","https://www.electriceyerock.com/2022/10/black-indians-of-new-orlean-musee-quai.html","https://www.electriceyerock.com/2020/10/musee-de-la-musique-paris.html","https://www.electriceyerock.com/2020/10/renaud-putain-dexpo-la-cite-de-la.html","https://www.electriceyerock.com/2019/08/play-it-loud-metropolitan-museum-of-art.html","https://www.electriceyerock.com/2016/12/rolling-stones-exhibitionism-industrie.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Exhorder","slug":"exhorder","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8279895402948590902"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8279895402948590902"],"articleUrls":["https://www.electriceyerock.com/2023/04/exhorder-trabendo-paris-april-26th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Exodus","slug":"exodus","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5101573600577112771","3271929683402210299"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5101573600577112771"],"articleUrls":["https://www.electriceyerock.com/2026/03/exodus-le-zenith-paris-march-24th-2026.html","https://www.electriceyerock.com/2025/09/extreme-metal-summit-at-le-zenith-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Eyehategod","slug":"eyehategod","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3213942361814118621"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3213942361814118621"],"articleUrls":["https://www.electriceyerock.com/2026/06/eyehategod-hellfest-clisson-june-21st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Fantastic Negrito","slug":"fantastic-negrito","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["6791410201906520068","3238188428152261263","8384960900160449170","9123153530844571684"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3238188428152261263","8384960900160449170","9123153530844571684"],"articleUrls":["https://www.electriceyerock.com/2024/11/an-interview-with-fantastic-negrito.html","https://www.electriceyerock.com/2024/10/fantastic-negrito-la-cigale-paris.html","https://www.electriceyerock.com/2023/02/fantastic-negrito-cafe-de-la-danse.html","https://www.electriceyerock.com/2019/07/fantastic-negrito-new-morning-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Field Music","slug":"field-music","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6772184343702161615"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6772184343702161615"],"articleUrls":["https://www.electriceyerock.com/2018/04/field-music-flow-paris-april-7th-2018.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Finn Forster","slug":"finn-forster","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5938203443627350397"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5938203443627350397"],"articleUrls":["https://www.electriceyerock.com/2025/04/finn-forster-le-zenith-paris-april-29th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Finneas","slug":"finneas","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7307331625092259553"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7307331625092259553"],"articleUrls":["https://www.electriceyerock.com/2025/05/finneas-le-trianon-paris-may-7th-2025.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Fish","slug":"fish","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7400155644942818891"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7400155644942818891"],"articleUrls":["https://www.electriceyerock.com/2015/01/fish-divan-du-monde-paris-january-27th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Fishbone","slug":"fishbone","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6612850487096331181"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6612850487096331181"],"articleUrls":["https://www.electriceyerock.com/2023/06/fishbone-bataclan-paris-june-16th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Fixation","slug":"fixation","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7915496285273791215"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7915496285273791215"],"articleUrls":["https://www.electriceyerock.com/2023/03/fixation-olympia-paris-march-26th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Flamin' Groovies","slug":"flamin-groovies","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2129145098460682857"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2129145098460682857"],"articleUrls":["https://www.electriceyerock.com/2017/09/flamin-groovies-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Flea \u0026 the Honora Band","slug":"flea-the-honora-band","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2464282514414023979"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/05/flea-honora-band-alhambra-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Fleshgod Apocalypse","slug":"fleshgod-apocalypse","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7941436331954190478"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7941436331954190478"],"articleUrls":["https://www.electriceyerock.com/2025/01/fleshgod-apocalypse-la-machine-du.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Floor Jansen","slug":"floor-jansen","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3124541008960499514"],"reviewedArticleIds":["3124541008960499514"],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/08/floor-jansen-releases-new-video-tour.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Floral Image","slug":"floral-image","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5455486479423134865"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5455486479423134865"],"articleUrls":["https://www.electriceyerock.com/2026/02/floral-image-cafe-de-la-danse-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"FM","slug":"fm","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4615242698479798071"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4615242698479798071"],"articleUrls":["https://www.electriceyerock.com/2018/10/fm-bataclan-paris-october-15th-2018.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Foals","slug":"foals","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5568433109304056152"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-foals-part-1-everything.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Foggy Bottom","slug":"foggy-bottom","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3942739848483624683"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3942739848483624683"],"articleUrls":["https://www.electriceyerock.com/2025/09/foggy-bottom-cafe-de-la-danse-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Folsom","slug":"folsom","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4376189645243318342"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/06/well-thats-embarrassing.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Fontaines D.C.","slug":"fontaines-d-c","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6860825237712842668"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/08/fontaines-dc-announce-new-album-listen.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Foo Fighters","slug":"foo-fighters","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3296346068464100057","1625753928574976008"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1625753928574976008"],"articleUrls":["https://www.electriceyerock.com/2026/02/foo-fighters-announce-new-album-share.html","https://www.electriceyerock.com/2017/07/foo-fighters-accorhotels-arena-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Foreigner","slug":"foreigner","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["543988672691727231","8953327828603612052"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8953327828603612052"],"articleUrls":["https://www.electriceyerock.com/2026/09/foreigner-foreigner-goes-unplugged-for.html","https://www.electriceyerock.com/2022/10/foreigner-salle-pleyel-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Fox Lake","slug":"fox-lake","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4056206503397676446"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4056206503397676446"],"articleUrls":["https://www.electriceyerock.com/2026/03/fox-lake-olympia-paris-march-15th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Francis Rossi \u0026 Hannah Rickard","slug":"francis-rossi-hannah-rickard","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7172630870315073451"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/francis-rossi-hannah-rickard-we-talk.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Frank Beard","slug":"frank-beard","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["ZZ Top"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed member relationship","Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["6325116386435382454"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/08/rip-frank-beard.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Frankie and the Witch Fingers","slug":"frankie-and-the-witch-fingers","aliases":["Frankie \u0026 The Witch Fingers"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["8732173558341441291","3284723116220572118","5613694712079551624"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/03/frankie-witch-fingers-to-fk-sht-up-in.html","https://www.electriceyerock.com/2025/11/frankie-and-witch-fingers-trabendo.html","https://www.electriceyerock.com/2025/07/frankie-and-witch-fingers-in-paris-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Franz Ferdinand","slug":"franz-ferdinand","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6106580409643228693","2879519085534176253"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/04/rock-en-seines-full-line-up-revealed.html","https://www.electriceyerock.com/2025/01/album-review-franz-ferdinand-human-fear.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Fred Wesley Generations Trio","slug":"fred-wesley-generations-trio","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5234475963389878611"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5234475963389878611"],"articleUrls":["https://www.electriceyerock.com/2026/03/fred-wesley-generations-trio-new.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"GA-20","slug":"ga-20","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["7905984601166164254","3453279719982101017","4530427964477194457","5936485630451589731"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4530427964477194457"],"articleUrls":["https://www.electriceyerock.com/2026/08/ga-20-bring-blues-back-to-paris-in-fall.html","https://www.electriceyerock.com/2025/08/check-out-ga-20s-new-ep-here.html","https://www.electriceyerock.com/2025/04/ga-20-les-etoiles-paris-april-28th-2025.html","https://www.electriceyerock.com/2025/04/ga-20-to-bring-their-heavy-roots-rock.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gaëlle Buswel","slug":"gaelle-buswel","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["9005315054237649956","965749336082689810"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9005315054237649956","965749336082689810"],"articleUrls":["https://www.electriceyerock.com/2026/06/gaelle-buswel-bataclan-paris-june-12th.html","https://www.electriceyerock.com/2024/04/gaelle-buswel-alhambra-paris-april-30th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Galactic Empire","slug":"galactic-empire","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2747266111883563852"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2747266111883563852"],"articleUrls":["https://www.electriceyerock.com/2023/11/galactic-empire-les-etoiles-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gang of Four","slug":"gang-of-four","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7449109629965869256"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7449109629965869256"],"articleUrls":["https://www.electriceyerock.com/2025/07/gang-of-four-le-trianon-paris-july-1st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gans","slug":"gans","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4719799020412306310"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4719799020412306310"],"articleUrls":["https://www.electriceyerock.com/2026/04/gans-bataclan-paris-april-21st-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Garbage","slug":"garbage","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["8655796508493972819","467799280343597649","11941408085034839","7733934893588440717"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8655796508493972819","7733934893588440717"],"articleUrls":["https://www.electriceyerock.com/2026/05/garbage-le-zenith-paris-may-25th-2026.html","https://www.electriceyerock.com/2026/01/garbage-and-skunk-anansie-in-paris-in.html","https://www.electriceyerock.com/2025/06/album-review-garbage-let-all-that-we.html","https://www.electriceyerock.com/2024/07/garbage-le-grand-rex-paris-july-6th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gary Clark Jr.","slug":"gary-clark-jr","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6685372077905901333","6004341781326066608","4028884412349133838"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6004341781326066608"],"articleUrls":["https://www.electriceyerock.com/2026/09/eric-claptons-crossroads-guitar.html","https://www.electriceyerock.com/2019/06/gary-clark-jr-la-cigale-paris-june-22nd.html","https://www.electriceyerock.com/2019/02/album-review-gary-clark-jr-signs.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gary Lucas","slug":"gary-lucas","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5593133533775041396","2146195367306729469"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2146195367306729469"],"articleUrls":["https://www.electriceyerock.com/2022/01/fridays-playlist-gary-lucas-sessions.html","https://www.electriceyerock.com/2021/11/gary-lucas-sunsetsunside-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gauvain Sers","slug":"gauvain-sers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["3193678338922733540","6874813744395277530","1149069951352273848"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6874813744395277530","1149069951352273848"],"articleUrls":["https://www.electriceyerock.com/2026/05/renaud-et-ses-invites-le-zenith-paris.html","https://www.electriceyerock.com/2017/05/gauvain-sers-le-zenith-paris-may-20th.html","https://www.electriceyerock.com/2016/10/gauvain-sers-zenith-paris-27-octobre.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Generation Sex","slug":"generation-sex","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7184280128899799870"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7184280128899799870"],"articleUrls":["https://www.electriceyerock.com/2023/07/generation-sex-la-defense-arena.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Genesis","slug":"genesis","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Steve Hackett","The Musical Box"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":4,"articleIds":["6424740744677579566","2986559290279888674","5309076457116702701","7833926848915439862"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5309076457116702701"],"articleUrls":["https://www.electriceyerock.com/2026/08/watch-hackett-rotherys-red-dragon-and.html","https://www.electriceyerock.com/2023/04/steve-hackett-genesis-revisited-la.html","https://www.electriceyerock.com/2022/03/genesis-la-defense-arena-nanterre-march.html","https://www.electriceyerock.com/2021/11/steve-hackett-genesis-revisited-salle.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Genesis Revisited","slug":"genesis-revisited","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Steve Hackett","Genesis"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["2986559290279888674","7833926848915439862"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/04/steve-hackett-genesis-revisited-la.html","https://www.electriceyerock.com/2021/11/steve-hackett-genesis-revisited-salle.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"George Clinton \u0026 Parliament/Funkadelic","slug":"george-clinton-parliament-funkadelic","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5788900228042170207"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2018/07/george-clinton-parliamentfunkadelic.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"George Thorogood \u0026 The Destroyers","slug":"george-thorogood-the-destroyers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3920511383150695095"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/06/george-thorogood-destroyers-bataclan.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ghost","slug":"ghost","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"common_word","identityEvidence":[],"articleCount":1,"articleIds":["5966631711946966036"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/04/album-review-ghost-skeleta.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Girl Tones","slug":"girl-tones","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5109215071216803279"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5109215071216803279"],"articleUrls":["https://www.electriceyerock.com/2025/02/girl-tones-le-zenith-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Girlschool","slug":"girlschool","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6795682918765690239"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6795682918765690239"],"articleUrls":["https://www.electriceyerock.com/2016/11/girlschool-le-trianon-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Glenn Hughes","slug":"glenn-hughes","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1388215988215862771","5626750354542005159"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5626750354542005159"],"articleUrls":["https://www.electriceyerock.com/2026/08/glenn-hughes-retires-from-touring.html","https://www.electriceyerock.com/2018/11/glenn-hughes-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Godsleep","slug":"godsleep","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7599656422397371754"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7599656422397371754"],"articleUrls":["https://www.electriceyerock.com/2026/05/godsleep-supersonic-records-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gogol Bordello","slug":"gogol-bordello","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":8,"articleIds":["4589048659110073883","686683043273130742","1192072344279455854","384659929520341241","7763652124365716246","1405281720820062054","3873589841824857591","962787080823286928"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["686683043273130742","7763652124365716246","962787080823286928"],"articleUrls":["https://www.electriceyerock.com/2025/11/gogol-bordello-announces-new-album.html","https://www.electriceyerock.com/2025/10/gogol-bordello-le-trianon-paris-october.html","https://www.electriceyerock.com/2025/10/a-conversation-with-eugene-hutz-of.html","https://www.electriceyerock.com/2025/03/gogol-bordello-to-embark-on-eu-tour-in.html","https://www.electriceyerock.com/2023/06/gogol-bordello-elysee-montmartre-paris.html","https://www.electriceyerock.com/2023/04/gogol-bordello-announces-new-tour.html","https://www.electriceyerock.com/2019/02/5-questions-with-boris-pelekh-of-gogol.html","https://www.electriceyerock.com/2017/12/gogol-bordello-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gonzalo Rubalcaba","slug":"gonzalo-rubalcaba","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3184102789250882467"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3184102789250882467"],"articleUrls":["https://www.electriceyerock.com/2022/11/gonzalo-rubalcaba-salle-pleyel-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gorgoroth","slug":"gorgoroth","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5383872472588361765"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5383872472588361765"],"articleUrls":["https://www.electriceyerock.com/2026/03/gorgoroth-petit-bain-paris-march-25th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gov't Mule","slug":"gov-t-mule","aliases":[],"alternateSpellings":[],"members":["Warren Haynes"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":5,"articleIds":["4403718647023411205","6672300345679873802","7447942750666479244","842379005049820687","6552731648461486696"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6672300345679873802","7447942750666479244","842379005049820687","6552731648461486696"],"articleUrls":["https://www.electriceyerock.com/2025/05/warren-haynes-to-play-solo-show-in.html","https://www.electriceyerock.com/2023/11/govt-mule-trianon-paris-november-11th.html","https://www.electriceyerock.com/2019/06/govt-mule-la-cigale-paris-june-4th-2019.html","https://www.electriceyerock.com/2017/10/govt-mule-le-trianon-paris-october-30th.html","https://www.electriceyerock.com/2015/05/govt-mule-la-cigale-paris-may-5-2015.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gregory Alan Isakov","slug":"gregory-alan-isakov","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4871648333923974603"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4871648333923974603"],"articleUrls":["https://www.electriceyerock.com/2022/11/gregory-alan-isakov-trabendo-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Grove","slug":"grove","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8209209496730363200"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8209209496730363200"],"articleUrls":["https://www.electriceyerock.com/2026/05/grove-le-zenith-paris-may-25th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Guantanamo School of Medicine","slug":"guantanamo-school-of-medicine","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Jello Biafra"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["610591521759724819"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2014/04/jello-biafra-guantanamo-school-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Guns N' Roses","slug":"guns-n-roses","aliases":[],"alternateSpellings":[],"members":["Axl Rose","Slash","Duff McKagan"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":10,"articleIds":["5630650432348165215","3094638451486709593","5367608758581641729","5470235059728414739","1353161037545135283","3977085606551960666","8472647389343679710","1428002177371234943","2309681460263700270","6486312901441181457"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3094638451486709593","5367608758581641729","1353161037545135283","3977085606551960666","8472647389343679710","1428002177371234943","2309681460263700270","6486312901441181457"],"articleUrls":["https://www.electriceyerock.com/2026/09/ozzys-final-goodbye-comes-to-big-screen.html","https://www.electriceyerock.com/2026/07/guns-n-roses-accor-arena-paris-july-3rd.html","https://www.electriceyerock.com/2026/07/guns-n-roses-accor-arena-paris-july-1st.html","https://www.electriceyerock.com/2023/12/fridays-playlist-2023-concerts.html","https://www.electriceyerock.com/2023/07/guns-n-roses-la-defense-arena-nanterre.html","https://www.electriceyerock.com/2018/06/guns-n-roses-stade-atlantique-bordeaux.html","https://www.electriceyerock.com/2018/06/guns-n-roses-download-paris-june-18th.html","https://www.electriceyerock.com/2017/07/guns-n-roses-stade-de-france-st-denis.html","https://www.electriceyerock.com/2016/08/guns-n-roses-qualcomm-stadium-san-diego.html","https://www.electriceyerock.com/2012/06/guns-n-roses-pop-bercy-paris-june-5-2012.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gus G","slug":"gus-g","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5626435909745339633"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5626435909745339633"],"articleUrls":["https://www.electriceyerock.com/2019/02/gus-g-bataclan-paris-february-15th-2019.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gyasi","slug":"gyasi","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["1518411335735396864","606922343052280491","6230675066732209620"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["606922343052280491"],"articleUrls":["https://www.electriceyerock.com/2026/09/gyasi-back-in-paris-next-month.html","https://www.electriceyerock.com/2025/10/gyasi-la-maroquinerie-paris-october.html","https://www.electriceyerock.com/2025/07/gyasi-returns-to-paris-in-september.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Gypsy Mitchell","slug":"gypsy-mitchell","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6836595303676454482"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6836595303676454482"],"articleUrls":["https://www.electriceyerock.com/2024/01/gypsy-mitchell-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"H.E.A.T.","slug":"h-e-a-t","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4221803233265176454"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4221803233265176454"],"articleUrls":["https://www.electriceyerock.com/2014/12/heat-la-fleche-dor-paris-december-9-2014.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Haken","slug":"haken","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8042170365059485826"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8042170365059485826"],"articleUrls":["https://www.electriceyerock.com/2023/03/haken-alhambra-paris-march-17th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Halestorm","slug":"halestorm","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["5630650432348165215","1008662494542736331","5345421111066808879","2873035756082618812","7908702992916700410"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1008662494542736331","2873035756082618812","7908702992916700410"],"articleUrls":["https://www.electriceyerock.com/2026/09/ozzys-final-goodbye-comes-to-big-screen.html","https://www.electriceyerock.com/2025/11/halestorm-olympia-paris-november-17th.html","https://www.electriceyerock.com/2025/02/black-sabbath-reunites-again.html","https://www.electriceyerock.com/2023/12/halestorm-la-cigale-paris-december-5th.html","https://www.electriceyerock.com/2022/11/halestorm-palais-des-sports-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Hana Lili","slug":"hana-lili","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5842162092798595760"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5842162092798595760"],"articleUrls":["https://www.electriceyerock.com/2026/02/hana-lili-le-hasard-ludique-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Hannah Ashcroft","slug":"hannah-ashcroft","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3666344107644206185"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3666344107644206185"],"articleUrls":["https://www.electriceyerock.com/2025/11/hannah-ashcroft-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Harry Merry","slug":"harry-merry","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3230830328464248208"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3230830328464248208"],"articleUrls":["https://www.electriceyerock.com/2015/03/harry-merry-trabendo-paris-march-2nd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Heartworms","slug":"heartworms","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["520693944237701025","4605552941596605267"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["520693944237701025"],"articleUrls":["https://www.electriceyerock.com/2025/03/heartworms-petit-bain-paris-march-1st.html","https://www.electriceyerock.com/2025/02/album-review-heartworms-glutton-for.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Heathen","slug":"heathen","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8617315296642199680"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8617315296642199680"],"articleUrls":["https://www.electriceyerock.com/2023/04/heathen-trabendo-paris-april-26th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Heather Nova","slug":"heather-nova","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4272502325403483269","9007875994632076088"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9007875994632076088"],"articleUrls":["https://www.electriceyerock.com/2026/09/heather-nova-plants-orchard-in-paris.html","https://www.electriceyerock.com/2022/10/heather-nova-alhambra-paris-october-8th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Heaven Shall Burn","slug":"heaven-shall-burn","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3137785946318253437","8546382252253966233"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8546382252253966233"],"articleUrls":["https://www.electriceyerock.com/2025/07/heaven-shall-burn-halo-effect-black.html","https://www.electriceyerock.com/2023/02/heaven-shall-burn-olympia-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Helloween","slug":"helloween","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["3212377548471415725","248900228927531487","5077706756120134860"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3212377548471415725","5077706756120134860"],"articleUrls":["https://www.electriceyerock.com/2026/06/helloween-hellfest-clisson-june-19th.html","https://www.electriceyerock.com/2025/02/new-halloween-anthology-and-40th.html","https://www.electriceyerock.com/2022/08/helloween-olympia-paris-august-30th-2022.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Hermano","slug":"hermano","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["7213580509485151050","1236032165753589625","2938833331470193571"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7213580509485151050"],"articleUrls":["https://www.electriceyerock.com/2026/05/hermano-la-maroquinerie-paris-may-7th.html","https://www.electriceyerock.com/2026/05/solace-la-maroquinerie-paris-may-7th.html","https://www.electriceyerock.com/2025/11/john-garcia-to-bring-hermano-back-to.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Hey Guy","slug":"hey-guy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3873589841824857591","6473484895491572240"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6473484895491572240"],"articleUrls":["https://www.electriceyerock.com/2019/02/5-questions-with-boris-pelekh-of-gogol.html","https://www.electriceyerock.com/2019/02/hey-guy-la-maroquinerie-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Hi-Stakes","slug":"hi-stakes","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5402902981736085369"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5402902981736085369"],"articleUrls":["https://www.electriceyerock.com/2026/09/hi-stakes-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"High Llamas","slug":"high-llamas","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8373703717852838003"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8373703717852838003"],"articleUrls":["https://www.electriceyerock.com/2025/04/high-llamas-petit-bain-paris-april-9th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Hohnen Ford","slug":"hohnen-ford","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4353113344356286896"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4353113344356286896"],"articleUrls":["https://www.electriceyerock.com/2025/05/hohnen-ford-le-trianon-paris-may-7th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Hollywood Vampires","slug":"hollywood-vampires","aliases":[],"alternateSpellings":[],"members":["Alice Cooper","Joe Perry","Johnny Depp","Tommy Henriksen"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":6,"articleIds":["7625644598739536459","473711683572999826","5671204747723809730","1141613613739830239","5801624021027322977","4735043238607415439"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["473711683572999826","5801624021027322977"],"articleUrls":["https://www.electriceyerock.com/2026/09/hollywood-vampires-doc-to-premiere-next.html","https://www.electriceyerock.com/2026/08/hollywood-vampires-adidas-arena-paris.html","https://www.electriceyerock.com/2026/01/the-hollywood-vampires-return-to-paris.html","https://www.electriceyerock.com/2023/06/backstage-with-hollywood-vampires.html","https://www.electriceyerock.com/2023/06/hollywood-vampires-zenith-paris-june.html","https://www.electriceyerock.com/2019/06/album-review-hollywood-vampires-rise.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Howling Giant","slug":"howling-giant","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2418529105226122113"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2418529105226122113"],"articleUrls":["https://www.electriceyerock.com/2026/05/howling-giant-supersonic-records-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Hozier","slug":"hozier","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6436184456409227078"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-hozier-wasteland-baby.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Humanist","slug":"humanist","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8011969686758942650","842686749237003390"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8011969686758942650","842686749237003390"],"articleUrls":["https://www.electriceyerock.com/2025/06/humanist-les-etoiles-paris-june-17th.html","https://www.electriceyerock.com/2024/06/humanist-olympia-paris-june-26th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Humanity's Last Breath","slug":"humanity-s-last-breath","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["67246261054153305","2040338046628387578"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2040338046628387578"],"articleUrls":["https://www.electriceyerock.com/2026/03/humanitys-last-breath-returns-to-paris.html","https://www.electriceyerock.com/2026/02/humanitys-last-breath-le-zenith-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Hypocrisy","slug":"hypocrisy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6356534180630724918","5084575298048159186"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6356534180630724918"],"articleUrls":["https://www.electriceyerock.com/2026/04/hypocrisy-la-machine-du-moulin-rouge.html","https://www.electriceyerock.com/2025/10/hypocrisy-abbath-vomitory-and-vreid.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"I Am Morbid","slug":"i-am-morbid","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["David Vincent"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["5000929518503021410"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/morbidfest-2026-line-up-announced.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ice Nine Kills","slug":"ice-nine-kills","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8785705770864916522"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8785705770864916522"],"articleUrls":["https://www.electriceyerock.com/2023/05/ice-nine-kills-stade-de-france-saint.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Iggor Cavalera","slug":"iggor-cavalera","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Sepultura"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":["Thrash Metal","Heavy Metal","Metal"],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist identity/genre","Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["4824964011678406265","2702510854733369571"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/11/attila-csihar-iggor-cavalera-mains.html","https://www.electriceyerock.com/2025/07/attila-csihar-and-iggor-cavalera-team.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Iggy Pop","slug":"iggy-pop","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5079821736142979867"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5079821736142979867"],"articleUrls":["https://www.electriceyerock.com/2016/05/iggy-pop-grand-rex-paris-may-15th-2016.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Immolation","slug":"immolation","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2729410319888905369","5273518328769851896"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2729410319888905369"],"articleUrls":["https://www.electriceyerock.com/2026/02/immolation-elysee-montmartre-paris.html","https://www.electriceyerock.com/2025/10/mayhem-marduk-and-immolation-join.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"In Flames","slug":"in-flames","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7936257074836491714","6410028586269535623"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6410028586269535623"],"articleUrls":["https://www.electriceyerock.com/2026/08/in-flames-trivium-join-forces-for.html","https://www.electriceyerock.com/2024/10/in-flames-zenith-paris-october-8th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Infected Rain","slug":"infected-rain","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4425256308984471145"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4425256308984471145"],"articleUrls":["https://www.electriceyerock.com/2025/01/infected-rain-la-machine-du-moulin.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Iron Maiden","slug":"iron-maiden","aliases":[],"alternateSpellings":[],"members":["Adrian Smith"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":10,"articleIds":["5253083620390741059","5351421170694900053","1013368678849109914","8252718640924088242","6773035069243546442","782501086093240448","7222916313010048448","8601567141336987278","8091008848481026673","5309724327077103570"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5253083620390741059","1013368678849109914","6773035069243546442","8091008848481026673","5309724327077103570"],"articleUrls":["https://www.electriceyerock.com/2026/06/iron-maiden-hellfest-clisson-june-19th.html","https://www.electriceyerock.com/2025/09/iron-maiden-to-film-live-dvd-in-paris.html","https://www.electriceyerock.com/2025/07/iron-maiden-la-defense-arena-nanterre.html","https://www.electriceyerock.com/2025/05/spoilers-check-out-iron-maidens-setlist.html","https://www.electriceyerock.com/2022/06/iron-maiden-paris-la-defense-arena.html","https://www.electriceyerock.com/2021/09/album-review-iron-maiden-senjutsu.html","https://www.electriceyerock.com/2020/08/fridays-mondays-playlist-mixing-desk.html","https://www.electriceyerock.com/2019/09/fridays-playlist-new-wave-of-british.html","https://www.electriceyerock.com/2018/07/iron-maiden-accorhotels-arena-bercy_6.html","https://www.electriceyerock.com/2018/07/iron-maiden-accorhotels-arena-bercy.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Israel Nash","slug":"israel-nash","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2069154460039980098"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2069154460039980098"],"articleUrls":["https://www.electriceyerock.com/2022/06/israel-nash-la-maroquinerie-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"J. Robbins","slug":"j-robbins","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3774282890303639249"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3774282890303639249"],"articleUrls":["https://www.electriceyerock.com/2026/06/j-robbins-elysee-montmartre-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jack Art","slug":"jack-art","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1292566489723740760"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1292566489723740760"],"articleUrls":["https://www.electriceyerock.com/2024/07/jack-art-la-cigale-paris-july-11th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"James Taylor","slug":"james-taylor","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["162222338845663966"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["162222338845663966"],"articleUrls":["https://www.electriceyerock.com/2022/09/james-taylor-olympia-paris-september.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jamie Saft \"New Zion Trio\"","slug":"jamie-saft-new-zion-trio","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6702814536492752926"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6702814536492752926"],"articleUrls":["https://www.electriceyerock.com/2020/02/jamie-saft-new-zion-trio-salle-jacques.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jane's Addiction","slug":"jane-s-addiction","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2785265879227566216","114701247927614517"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["114701247927614517"],"articleUrls":["https://www.electriceyerock.com/2025/12/is-janes-addiction-getting-back-together.html","https://www.electriceyerock.com/2024/06/janes-addiction-olympia-paris-june-26th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jared James Nichols","slug":"jared-james-nichols","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":6,"articleIds":["2158526771076424734","9019024530635074443","5773997494058785894","2123436390311896353","2271403461628075170","1281976931004426518"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2158526771076424734","9019024530635074443","2271403461628075170","1281976931004426518"],"articleUrls":["https://www.electriceyerock.com/2026/06/jared-james-nichols-bataclan-paris-june.html","https://www.electriceyerock.com/2025/11/jared-james-nichols-cafe-de-la-danse.html","https://www.electriceyerock.com/2025/10/check-out-jared-james-nichols-new-video.html","https://www.electriceyerock.com/2025/07/jared-james-nichols-brings-his-blues.html","https://www.electriceyerock.com/2024/03/jared-james-nichols-bataclan-paris.html","https://www.electriceyerock.com/2015/04/jared-james-nichols-palais-des-sports.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jason Isbell","slug":"jason-isbell","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Jason Isbell and the 400 Unit"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":3,"articleIds":["4328091543971761949","8433241463329456956","5617990215002944211"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/03/album-review-jason-isbell-foxes-in-snow.html","https://www.electriceyerock.com/2023/12/december-22nd-2023-best-of-2023.html","https://www.electriceyerock.com/2017/11/jason-isbell-400-unit-cafe-de-la-danse.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jason Isbell and the 400 Unit","slug":"jason-isbell-and-the-400-unit","aliases":["400 Unit","Jason Isbell \u0026 the 400 Unit","The 400 Unit"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Jason Isbell"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["8433241463329456956"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/12/december-22nd-2023-best-of-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jawhar","slug":"jawhar","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8062554286814399277"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8062554286814399277"],"articleUrls":["https://www.electriceyerock.com/2025/11/jawhar-palais-de-la-porte-doree-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jay Bellerose","slug":"jay-bellerose","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5704849304192694541"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/04/album-review-t-bone-burnett-jay.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jazz à la Villette","slug":"jazz-a-la-villette","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3443810117381082199","5438955098219760565"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/08/jazz-la-villette-releases-2026-line-up.html","https://www.electriceyerock.com/2025/05/jazz-la-villette-releases-2025-line-up.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"JD McPherson","slug":"jd-mcpherson","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8803249220665003401"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8803249220665003401"],"articleUrls":["https://www.electriceyerock.com/2025/05/jd-mcpherson-le-trabendo-paris-may-30th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jeff Beck","slug":"jeff-beck","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":9,"articleIds":["4841738979345471099","6587838000013709121","7499260740496628830","258061909540315964","2390240941853052409","6731463045935653908","5026586123874537903","8325574670267436352","854731306838916045"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5026586123874537903","8325574670267436352","854731306838916045"],"articleUrls":["https://www.electriceyerock.com/2025/01/watch-jeff-beck-auction-live.html","https://www.electriceyerock.com/2023/01/fridays-playlist-ripjb.html","https://www.electriceyerock.com/2023/01/rip-jeff-beck.html","https://www.electriceyerock.com/2022/07/jeff-beck-feat-johnny-depp-olympia.html","https://www.electriceyerock.com/2020/02/fridays-playlist-awesome-guitar-solos.html","https://www.electriceyerock.com/2019/06/mondays-playlist-jeff-beck-sessions.html","https://www.electriceyerock.com/2018/06/jeff-beck-olympia-paris.html","https://www.electriceyerock.com/2016/10/jeff-beck-salle-pleyel-paris-october.html","https://www.electriceyerock.com/2014/05/jeff-beck-grand-rex-paris-may-27-2014.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jeff Beck feat. Johnny Depp","slug":"jeff-beck-feat-johnny-depp","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["258061909540315964"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2022/07/jeff-beck-feat-johnny-depp-olympia.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jeffrey Foucault","slug":"jeffrey-foucault","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5516119256703621245"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5516119256703621245"],"articleUrls":["https://www.electriceyerock.com/2022/11/jeffrey-foucault-trabendo-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jello Biafra","slug":"jello-biafra","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Guantanamo School of Medicine"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["7816423334404651156","610591521759724819"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/03/jello-biafra-suffers-stroke.html","https://www.electriceyerock.com/2014/04/jello-biafra-guantanamo-school-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jello Biafra \u0026 the Guantanamo School of Medicine","slug":"jello-biafra-the-guantanamo-school-of-medicine","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["610591521759724819"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2014/04/jello-biafra-guantanamo-school-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jerry Joseph","slug":"jerry-joseph","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2203486788621291531"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2203486788621291531"],"articleUrls":["https://www.electriceyerock.com/2022/06/jerry-joseph-la-maroquinerie-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jesse Malin","slug":"jesse-malin","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5504256147153167654"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5504256147153167654"],"articleUrls":["https://www.electriceyerock.com/2023/02/jesse-malin-la-boule-noire-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jesse Sykes with Phil Wandscher \u0026 Bill Herzog","slug":"jesse-sykes-with-phil-wandscher-bill-herzog","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9050759823737976746"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2024/04/jesse-sykes-with-phil-wandscher-bill.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jessica Hernandez \u0026 the Deltas","slug":"jessica-hernandez-the-deltas","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8597019879246127985"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2015/04/jessica-hernandez-deltas-bataclan-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jethro Tull","slug":"jethro-tull","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["19062744244282763","3469018692700504561","5369746492523905615"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["19062744244282763","5369746492523905615"],"articleUrls":["https://www.electriceyerock.com/2025/04/jethro-tull-olympia-paris-april-26th.html","https://www.electriceyerock.com/2025/01/jethro-tull-unveils-24th-studio-album.html","https://www.electriceyerock.com/2022/11/jethro-tull-olympia-paris-november-17th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jimmie Vaughan","slug":"jimmie-vaughan","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["324808581691033890"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-jimmie-vaughan-baby-please.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jinjer","slug":"jinjer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["1352464812074978744","4876297327924346160","4611125703140813573","8783181135519845741"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8783181135519845741"],"articleUrls":["https://www.electriceyerock.com/2025/06/jinjer-announces-2026-european.html","https://www.electriceyerock.com/2025/02/album-review-jinjer-duel.html","https://www.electriceyerock.com/2025/01/listen-to-title-track-from-jinjers.html","https://www.electriceyerock.com/2024/10/jinjer-le-zenith-paris-october-30th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"JJ Wilde","slug":"jj-wilde","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4558554812800457214"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4558554812800457214"],"articleUrls":["https://www.electriceyerock.com/2021/12/jj-wilde-la-maroquinerie-paris-december.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Joe Black","slug":"joe-black","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2965318677285345240"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2965318677285345240"],"articleUrls":["https://www.electriceyerock.com/2026/09/joe-black-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Joe Bonamassa","slug":"joe-bonamassa","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6685372077905901333","955151783234165710","2564371584694138097"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["955151783234165710"],"articleUrls":["https://www.electriceyerock.com/2026/09/eric-claptons-crossroads-guitar.html","https://www.electriceyerock.com/2026/04/joe-bonamassa-la-seine-musicale.html","https://www.electriceyerock.com/2025/10/joe-bonamassa-at-la-seine-musicale-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Joe Perry","slug":"joe-perry","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Hollywood Vampires"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["7625644598739536459","1141613613739830239"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/hollywood-vampires-doc-to-premiere-next.html","https://www.electriceyerock.com/2023/06/backstage-with-hollywood-vampires.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Joe Satriani","slug":"joe-satriani","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6762678792352595545","6688351780588991041","8888545019230039750"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8888545019230039750"],"articleUrls":["https://www.electriceyerock.com/2026/09/joe-satriani-and-steve-vai-announce.html","https://www.electriceyerock.com/2025/01/satchvai-band-announce-band-line-up.html","https://www.electriceyerock.com/2023/05/joe-satriani-olympia-paris-may-21st-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Joey Valence \u0026 Brae","slug":"joey-valence-brae","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5085989194611451056"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/05/joey-valence-brae-bataclan-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"John Fogerty","slug":"john-fogerty","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5091471589685997363","4082211306607194716"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4082211306607194716"],"articleUrls":["https://www.electriceyerock.com/2025/02/john-fogerty-returns-to-paris.html","https://www.electriceyerock.com/2023/05/john-fogerty-seine-musicale-boulogne.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"John Garcia","slug":"john-garcia","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7213580509485151050","2938833331470193571"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/05/hermano-la-maroquinerie-paris-may-7th.html","https://www.electriceyerock.com/2025/11/john-garcia-to-bring-hermano-back-to.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"John Hiatt \u0026 the Goners feat. Sonny Landreth","slug":"john-hiatt-the-goners-feat-sonny-landreth","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4488577314972148020"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2018/07/john-hiatt-gones-feat-sonny-landreth.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"John Mayall","slug":"john-mayall","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2092874145357479217","1837139612629277447"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2092874145357479217"],"articleUrls":["https://www.electriceyerock.com/2019/04/john-mayall-bataclan-paris-april-11th.html","https://www.electriceyerock.com/2019/02/album-review-john-mayall-nobody-told-me.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"John Mayer","slug":"john-mayer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1862363198144747089"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1862363198144747089"],"articleUrls":["https://www.electriceyerock.com/2024/03/john-mayer-accor-arena-paris-march-24th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"John McLaughlin","slug":"john-mclaughlin","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6685372077905901333","2260864955456505357","2932159454732915316"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2260864955456505357","2932159454732915316"],"articleUrls":["https://www.electriceyerock.com/2026/09/eric-claptons-crossroads-guitar.html","https://www.electriceyerock.com/2022/05/john-mclaughlin-lauditorium-de-la-seine.html","https://www.electriceyerock.com/2017/03/john-mclaughlin-new-morning-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"John Parr","slug":"john-parr","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7624659814878571014"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7624659814878571014"],"articleUrls":["https://www.electriceyerock.com/2018/06/john-parr-olympia-paris-june-9th-2018.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"John Scofield","slug":"john-scofield","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4253062553459285019"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2022/09/scary-goldings-feat-john-scofield.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Johnny Depp","slug":"johnny-depp","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Hollywood Vampires"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":3,"articleIds":["7625644598739536459","1141613613739830239","258061909540315964"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/hollywood-vampires-doc-to-premiere-next.html","https://www.electriceyerock.com/2023/06/backstage-with-hollywood-vampires.html","https://www.electriceyerock.com/2022/07/jeff-beck-feat-johnny-depp-olympia.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jonathan Frith","slug":"jonathan-frith","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8493512206612781051"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8493512206612781051"],"articleUrls":["https://www.electriceyerock.com/2022/10/jonathan-frith-alhambra-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Jonny Lang","slug":"jonny-lang","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2884035839611152931","2699010209187252021"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2884035839611152931","2699010209187252021"],"articleUrls":["https://www.electriceyerock.com/2019/05/jonny-lang-la-cigale-paris-may-26th-2019.html","https://www.electriceyerock.com/2014/04/jonny-lang-olympia-paris-april-28-2014_28.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Josie","slug":"josie","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["907609721358215156"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["907609721358215156"],"articleUrls":["https://www.electriceyerock.com/2023/08/josie-les-etoiles-paris-august-30th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Judas Priest","slug":"judas-priest","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6842723166407714222","336080689831918033"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["336080689831918033"],"articleUrls":["https://www.electriceyerock.com/2026/03/judas-priest-returns-to-paris-in.html","https://www.electriceyerock.com/2015/06/judas-priest-zenith-paris-june-17-2015.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Julia Cumming","slug":"julia-cumming","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7802553375958303736","1043110886731197805"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7802553375958303736"],"articleUrls":["https://www.electriceyerock.com/2026/05/julia-cumming-larchipel-paris-may-20th.html","https://www.electriceyerock.com/2026/02/julia-cumming-releases-first-solo-track.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Julien Gasc Duo / avec Nina Savary","slug":"julien-gasc-duo-avec-nina-savary","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5302813021171820576"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/04/julien-gasco-duo-avec-nina-savary-petit.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Justyna Kelley","slug":"justyna-kelley","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["270160858118860890"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["270160858118860890"],"articleUrls":["https://www.electriceyerock.com/2024/04/justyna-kelley-le-sub-pigalle-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Karen O \u0026 Danger Mouse","slug":"karen-o-danger-mouse","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4294605883112371763"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/karen-o-danger-mouse-lux-prima.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Katatonia","slug":"katatonia","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["21694252781698619"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/09/katatonia-returns-to-paris-in-december.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Katie Henry","slug":"katie-henry","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["495201582161754154"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["495201582161754154"],"articleUrls":["https://www.electriceyerock.com/2024/02/katie-henry-new-morning-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Keb' Mo'","slug":"keb-mo","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":6,"articleIds":["6685372077905901333","9102061057880445300","6611739177148842838","7694146401260249927","3589524876679899748","7025511646121489325"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9102061057880445300","7025511646121489325"],"articleUrls":["https://www.electriceyerock.com/2026/09/eric-claptons-crossroads-guitar.html","https://www.electriceyerock.com/2026/06/keb-mo-bataclan-paris-june-12th-2026.html","https://www.electriceyerock.com/2026/02/keb-mo-returns-to-paris-in-spring.html","https://www.electriceyerock.com/2025/05/album-review-taj-mahal-keb-mo-room-on.html","https://www.electriceyerock.com/2019/06/album-review-keb-mo-oklahoma.html","https://www.electriceyerock.com/2016/07/keb-mo-new-morning-paris-july-6th-2016.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Keefus Ciancia","slug":"keefus-ciancia","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5704849304192694541"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/04/album-review-t-bone-burnett-jay.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kenny Mason","slug":"kenny-mason","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7389678828064609520"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7389678828064609520"],"articleUrls":["https://www.electriceyerock.com/2026/08/kenny-mason-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Khamari","slug":"khamari","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8032662639432856356"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8032662639432856356"],"articleUrls":["https://www.electriceyerock.com/2026/08/khamari-le-trianon-paris-august-31st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kid Congo and the Pink Monkey Birds","slug":"kid-congo-and-the-pink-monkey-birds","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4996563587352633649"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/10/kid-congo-and-pink-monkey-birds-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kid Congo \u0026 the Pink Money Birds","slug":"kid-congo-the-pink-money-birds","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2666842733030736701"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2024/09/kid-congo-pink-money-birds-trabendo.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kiefer Sutherland","slug":"kiefer-sutherland","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1556971367948350574"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1556971367948350574"],"articleUrls":["https://www.electriceyerock.com/2026/05/kiefer-sutherland-alhambra-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Killer Kin","slug":"killer-kin","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["9173032331279230009","4264209151906199617","2777560066932310560","8618368759909585475","2449100182166302159"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9173032331279230009","8618368759909585475"],"articleUrls":["https://www.electriceyerock.com/2026/09/killer-kin-le-klub-paris-september-3rd.html","https://www.electriceyerock.com/2026/08/check-out-killer-kins-new-single-one.html","https://www.electriceyerock.com/2026/05/killer-kin-returns-to-paris-to-fuck.html","https://www.electriceyerock.com/2025/07/killer-kin-la-mecanique-ondulatoire.html","https://www.electriceyerock.com/2025/07/the-darts-killer-kin-join-forces-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kimberose","slug":"kimberose","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4368114521545784760"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4368114521545784760"],"articleUrls":["https://www.electriceyerock.com/2024/07/kimberos-la-seine-musicale-boulogne.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"King Crimson","slug":"king-crimson","aliases":[],"alternateSpellings":[],"members":["Robert Fripp","Pat Mastelotto","Gavin Harrison"],"formerMembers":["Adrian Belew"],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":10,"articleIds":["3858850949908193385","2264143435206971623","5527864408487983336","796317120061443428","2172863284310974577","7600646654184497591","6079774829657245216","2508702198050233138","5196387953909219674","6618389109161826794"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7600646654184497591","6079774829657245216","2508702198050233138","5196387953909219674","6618389109161826794"],"articleUrls":["https://www.electriceyerock.com/2026/09/stick-mens-new-album-comes-out-today.html","https://www.electriceyerock.com/2026/08/a-different-beat-terry-bozzio-steps-in.html","https://www.electriceyerock.com/2025/12/beat-coming-to-paris-to-play-1980s-king.html","https://www.electriceyerock.com/2019/10/fridays-playlist-robert-fripp-sessions.html","https://www.electriceyerock.com/2019/03/6-questions-with-pat-mastelotto-from.html","https://www.electriceyerock.com/2018/11/king-crimson-olympia-paris-november_17.html","https://www.electriceyerock.com/2018/11/king-crimson-olympia-paris-november_16.html","https://www.electriceyerock.com/2018/11/king-crimson-olympia-paris-november.html","https://www.electriceyerock.com/2016/12/king-crimson-salle-pleyel-paris_4.html","https://www.electriceyerock.com/2016/12/king-crimson-salle-pleyel-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"King's X","slug":"king-s-x","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4578936690298774641"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4578936690298774641"],"articleUrls":["https://www.electriceyerock.com/2017/06/kings-x-le-forum-vaureal-june-20th-2017.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kiss","slug":"kiss","aliases":["KISS"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"common_word","identityEvidence":[],"articleCount":3,"articleIds":["6291159384653057429","2494346226766657549","1725274702170509536"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1725274702170509536"],"articleUrls":["https://www.electriceyerock.com/2025/10/fridays-playlist-rip-space-ace.html","https://www.electriceyerock.com/2025/10/rip-ace-frehley.html","https://www.electriceyerock.com/2015/06/kiss-le-zenith-paris-june-16-2015.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Klone","slug":"klone","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["481347975268092715"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["481347975268092715"],"articleUrls":["https://www.electriceyerock.com/2023/03/klone-olympia-paris-march-26th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Knives","slug":"knives","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4906677159378017070"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4906677159378017070"],"articleUrls":["https://www.electriceyerock.com/2025/11/knives-elysee-montmartre-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Knower","slug":"knower","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["104791562726771723"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2022/09/knower-grande-halle-de-la-villette.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kreator","slug":"kreator","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["1596508426207222009","475473061760068991","3271929683402210299","9137303205290922293"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1596508426207222009","9137303205290922293"],"articleUrls":["https://www.electriceyerock.com/2026/03/kreator-le-zenith-paris-march-24th-2026.html","https://www.electriceyerock.com/2026/01/album-review-kreator-krushers-of-world.html","https://www.electriceyerock.com/2025/09/extreme-metal-summit-at-le-zenith-in.html","https://www.electriceyerock.com/2023/02/kreator-olympia-paris-february-27th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kris Barras Band","slug":"kris-barras-band","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["4322948505383757222","6389498739547717890","106763784705349607","4671448874052103135","2547368597847191689"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["106763784705349607","4671448874052103135","2547368597847191689"],"articleUrls":["https://www.electriceyerock.com/2026/09/kris-barras-calls-time-on-music-career.html","https://www.electriceyerock.com/2026/08/listen-to-new-kris-barras-band-album.html","https://www.electriceyerock.com/2026/02/kris-barras-band-le-trianon-paris.html","https://www.electriceyerock.com/2024/03/kris-barras-band-backstage-by-mill.html","https://www.electriceyerock.com/2019/05/kris-barras-la-cigale-paris-may-26th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kula Shaker","slug":"kula-shaker","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5649434670379571069","6252570856062940645"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5649434670379571069"],"articleUrls":["https://www.electriceyerock.com/2026/02/kula-shaker-cafe-de-la-danse-paris.html","https://www.electriceyerock.com/2025/10/kula-shaker-returns-to-paris-in-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Kvelertak","slug":"kvelertak","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2854788050461900608"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2854788050461900608"],"articleUrls":["https://www.electriceyerock.com/2017/09/kvelartak-accorhotels-arena-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"L.A. Guns","slug":"l-a-guns","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4590250735296828430"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/03/la-guns-return-to-paris-area-in-fall.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"L7","slug":"l7","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1430847515270941768","1359080831214302656"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1359080831214302656"],"articleUrls":["https://www.electriceyerock.com/2026/07/jennifer-finch-diagnosed-with-brain.html","https://www.electriceyerock.com/2024/06/l7-trianon-paris-june-18th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"La Femme","slug":"la-femme","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3570817321938155623"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3570817321938155623"],"articleUrls":["https://www.electriceyerock.com/2025/11/la-femme-accor-arena-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lacuna Coil","slug":"lacuna-coil","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5723421924180037658","7169109607416250804"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7169109607416250804"],"articleUrls":["https://www.electriceyerock.com/2025/01/lacuna-coil-to-embark-on-european-tour.html","https://www.electriceyerock.com/2019/12/lacuna-coil-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lady Gaga","slug":"lady-gaga","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1039600982263083677"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/03/album-review-lady-gaga-mayhem.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lamb of God","slug":"lamb-of-god","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5903553664063556506"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5903553664063556506"],"articleUrls":["https://www.electriceyerock.com/2023/02/lamb-of-god-olympia-paris-february-27th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Larkin Poe","slug":"larkin-poe","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["6707682040028707590","6110362185132413252","4051530562892602291","1147845007217137115"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6707682040028707590","1147845007217137115"],"articleUrls":["https://www.electriceyerock.com/2025/01/larkin-poe-fnac-forum-paris-january.html","https://www.electriceyerock.com/2025/01/album-review-larkin-poe-bloom.html","https://www.electriceyerock.com/2025/01/southern-rock-sister-duo-larkin-poe.html","https://www.electriceyerock.com/2023/10/larkin-poe-olympia-paris-october-15th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Las Robertas","slug":"las-robertas","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3821025316444327158"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3821025316444327158"],"articleUrls":["https://www.electriceyerock.com/2026/07/las-robertas-petit-bain-paris-july-28th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Last In Line","slug":"last-in-line","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["688952250604175832","1133751506842444419"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-last-in-line-ii.html","https://www.electriceyerock.com/2016/11/the-last-in-line-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Laura Cox","slug":"laura-cox","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7339455199660150053","5095494649785496556"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7339455199660150053"],"articleUrls":["https://www.electriceyerock.com/2026/04/laura-cox-le-trianon-paris-april-10th.html","https://www.electriceyerock.com/2026/02/laura-cox-to-headline-le-trianon-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lee Fields \u0026 the Expressions","slug":"lee-fields-the-expressions","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3428096679934966201"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/04/album-review-lee-fields-expressions-it.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lemonheads","slug":"lemonheads","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6325919426915859302","1860611388157346330"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/09/the-lemonheads-cafe-de-la-danse-paris.html","https://www.electriceyerock.com/2025/07/the-lemonheads-return-to-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Les Insus?","slug":"les-insus","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5932667059502062101"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5932667059502062101"],"articleUrls":["https://www.electriceyerock.com/2016/11/les-insus-telephone-le-zenith-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Les Insus? (Téléphone)","slug":"les-insus-telephone","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5932667059502062101"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2016/11/les-insus-telephone-le-zenith-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lettuce","slug":"lettuce","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5225277451446469901"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5225277451446469901"],"articleUrls":["https://www.electriceyerock.com/2022/09/lettuce-alhambra-paris-september-23rd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lev Radagan","slug":"lev-radagan","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7880199858334241472"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7880199858334241472"],"articleUrls":["https://www.electriceyerock.com/2026/08/lev-radagan-le-klub-paris-august-21st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lex Koritni","slug":"lex-koritni","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6218365527554360270"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6218365527554360270"],"articleUrls":["https://www.electriceyerock.com/2018/11/lex-koritni-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Leyla McCalla","slug":"leyla-mccalla","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["880770991428518838","1130055652741736587","4614189874994554436","5585354422424850219"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["880770991428518838","4614189874994554436","5585354422424850219"],"articleUrls":["https://www.electriceyerock.com/2025/11/leyla-mccalla-palais-de-la-porte-doree.html","https://www.electriceyerock.com/2025/09/leyla-mccalla-returns-to-paris-in.html","https://www.electriceyerock.com/2024/11/leyla-mccalla-la-maroquinerie-paris.html","https://www.electriceyerock.com/2024/02/leyla-mccalla-maison-des-arts-creteil.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lil2Hood AKA Fla$h","slug":"lil2hood-aka-fla-h","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3741513889019491512"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3741513889019491512"],"articleUrls":["https://www.electriceyerock.com/2024/12/lil2hood-aka-flah-olympia-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Limp Bizkit","slug":"limp-bizkit","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["402855955698708333","6074366950004105640"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["402855955698708333","6074366950004105640"],"articleUrls":["https://www.electriceyerock.com/2026/06/limp-bizkit-hellfest-clisson-june-20th.html","https://www.electriceyerock.com/2025/04/limp-bizkit-accor-arena-paris-april-2nd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Little Caesar","slug":"little-caesar","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5882937574116401257","3835625014416233068"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3835625014416233068"],"articleUrls":["https://www.electriceyerock.com/2026/09/little-caesar-take-long-road-to-mennecy.html","https://www.electriceyerock.com/2021/10/little-caesar-les-etoiles-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Little Steven","slug":"little-steven","aliases":["Steven Van Zandt"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Disciples of Soul"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["1774357647680434185","9137332108222921138"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-little-steven-disciples-of.html","https://www.electriceyerock.com/2017/06/little-steven-disciples-of-soul-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Little Steven and The Disciples of Soul","slug":"little-steven-and-the-disciples-of-soul","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1774357647680434185","9137332108222921138"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-little-steven-disciples-of.html","https://www.electriceyerock.com/2017/06/little-steven-disciples-of-soul-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Liv Kristine","slug":"liv-kristine","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7233196369311677074"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/04/album-review-liv-kristine-amor-vincit.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Live","slug":"live","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"common_word","identityEvidence":[],"articleCount":25,"articleIds":["4992112942617838312","1990071812697989870","8369482982648838701","3193678338922733540","7213580509485151050","1236032165753589625","3369664577012776949","1052263388570635133","1370985177515169786","7747051418479519171","5812296869669900489","8515585328025771664","8280766367239870439","1158533944436168877","2453247207379116964","4990618957356963517","3263712740305653999","6807292034630273282","8630364014249013251","258200618303223343","1149069951352273848","3805993242878470631","6869406512059463906","6457057854889587003","8425485801655347107"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/08/watch-sparks-rock-en-seine-2026-set.html","https://www.electriceyerock.com/2026/08/the-first-live-album-by-sparks-is-here.html","https://www.electriceyerock.com/2026/06/hellfest-2026.html","https://www.electriceyerock.com/2026/05/renaud-et-ses-invites-le-zenith-paris.html","https://www.electriceyerock.com/2026/05/hermano-la-maroquinerie-paris-may-7th.html","https://www.electriceyerock.com/2026/05/solace-la-maroquinerie-paris-may-7th.html","https://www.electriceyerock.com/2026/04/the-lowland-brothers-le-trianon-paris.html","https://www.electriceyerock.com/2025/05/the-lumineers-adidas-arena-paris-may.html","https://www.electriceyerock.com/2024/11/robert-jon-wreck-trabendo-paris.html","https://www.electriceyerock.com/2024/07/bad-religion-elysee-montmartre-paris.html","https://www.electriceyerock.com/2022/10/trust-olympia-paris-october-19th-2022.html","https://www.electriceyerock.com/2022/06/rosalie-cunningham-la-maroquinerie.html","https://www.electriceyerock.com/2020/01/ange-le-trianon-paris-31-janitor-2020.html","https://www.electriceyerock.com/2020/01/fridays-playlist-great-live.html","https://www.electriceyerock.com/2019/11/supreme-ntm-accorhotels-arena-paris-23.html","https://www.electriceyerock.com/2018/07/steve-earle-dukes-trabendo-paris-july.html","https://www.electriceyerock.com/2018/07/the-mastersons-trabendo-paris-july-2nd.html","https://www.electriceyerock.com/2017/11/the-tubes-sse-arena-wembley-london.html","https://www.electriceyerock.com/2017/10/cage-elephant-u-arena-nanterre-october.html","https://www.electriceyerock.com/2016/11/william-tyler-casino-de-paris-november.html","https://www.electriceyerock.com/2016/10/gauvain-sers-zenith-paris-27-octobre.html","https://www.electriceyerock.com/2016/04/the-posies-point-ephemere-paris-april_8.html","https://www.electriceyerock.com/2016/04/pere-ubu-le-point-fmr-paris-april-7th_7.html","https://www.electriceyerock.com/2014/06/prince-zenith-paris-june-6th-2014.html","https://www.electriceyerock.com/1996/12/popa-chubby-chicago-blues-new-york-city.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lloyd Cole","slug":"lloyd-cole","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["5828370490786402691","4310058418101605876","4261253263129336215"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5828370490786402691","4261253263129336215"],"articleUrls":["https://www.electriceyerock.com/2025/10/lloyd-cole-athenee-theatre-louis-jouvet.html","https://www.electriceyerock.com/2025/03/lloyd-cole-to-play-two-intimate-shows.html","https://www.electriceyerock.com/2023/11/lloyd-cole-trianon-paris-november-4th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Loading Data","slug":"loading-data","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["627495749006323358","6493087066035548895"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6493087066035548895"],"articleUrls":["https://www.electriceyerock.com/2025/12/a-conversation-with-drink-sea.html","https://www.electriceyerock.com/2014/12/loading-data-point-ephemere-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lorna Shore","slug":"lorna-shore","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7122850318289223383","9096230453741630867"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7122850318289223383"],"articleUrls":["https://www.electriceyerock.com/2026/02/lorna-shore-le-zenith-paris-february.html","https://www.electriceyerock.com/2025/11/lorna-shore-headlining-ultimate.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lucifer","slug":"lucifer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["613398062003014092"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["613398062003014092"],"articleUrls":["https://www.electriceyerock.com/2024/02/lucifer-petit-bain-paris-february-16th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lucinda Williams","slug":"lucinda-williams","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4377795421729974864"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4377795421729974864"],"articleUrls":["https://www.electriceyerock.com/2025/06/lucinda-williams-le-trianon-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Luke Combs","slug":"luke-combs","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3702950745638022753"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3702950745638022753"],"articleUrls":["https://www.electriceyerock.com/2023/10/luke-combs-la-cigale-paris-october-8th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Lynyrd Skynyrd","slug":"lynyrd-skynyrd","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["3411007098541971173","5644605888521646387","1203833636792204894","4505518906705641971","6138136155605945163"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5644605888521646387","6138136155605945163"],"articleUrls":["https://www.electriceyerock.com/2026/09/lynyrd-skynyrd-return-to-paris-in-june.html","https://www.electriceyerock.com/2025/07/lynyrd-skynyrd-le-zenith-paris-july.html","https://www.electriceyerock.com/2025/01/lynyrd-skynyrd-brings-south-to-paris.html","https://www.electriceyerock.com/2020/09/fridays-playlist-southern-rock-epics.html","https://www.electriceyerock.com/2015/04/lynyrd-skynyrd-palais-des-sports-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"M-Pire of Evil","slug":"m-pire-of-evil","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["789078861455841509"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["789078861455841509"],"articleUrls":["https://www.electriceyerock.com/2015/01/m-pire-of-evil-divan-du-monde-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Maceo Parker","slug":"maceo-parker","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3409530820790243205"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3409530820790243205"],"articleUrls":["https://www.electriceyerock.com/2014/09/maceo-parker-cite-de-la-musique-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Macklemore","slug":"macklemore","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5960599572313147292","6881327348519556993"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6881327348519556993"],"articleUrls":["https://www.electriceyerock.com/2026/09/macklemores-newly-freed-schedule-leads.html","https://www.electriceyerock.com/2023/04/macklemore-zenith-paris-april-18th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Madeline Goldstein","slug":"madeline-goldstein","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6513626597976189352"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6513626597976189352"],"articleUrls":["https://www.electriceyerock.com/2025/04/madeline-goldstein-trabendo-paris-april.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Madonna","slug":"madonna","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7662288437163274454"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7662288437163274454"],"articleUrls":["https://www.electriceyerock.com/2023/11/madonna-accor-arena-paris-november-12th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Maggie Lindemann","slug":"maggie-lindemann","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["718651842172965684","854718140942769510"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["718651842172965684"],"articleUrls":["https://www.electriceyerock.com/2026/04/maggie-lindemann-alhambra-paris-april.html","https://www.electriceyerock.com/2025/10/maggie-lindemann-to-play-intimate-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mai Mai Mai","slug":"mai-mai-mai","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2837269347205445689"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2837269347205445689"],"articleUrls":["https://www.electriceyerock.com/2025/03/mai-mai-mai-petit-bain-paris-march-1st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Maia Kalwill","slug":"maia-kalwill","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8057915442829226110"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8057915442829226110"],"articleUrls":["https://www.electriceyerock.com/2025/05/maia-kalwill-le-trianon-paris-may-19th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Malted Milk","slug":"malted-milk","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5979212723239966273"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5979212723239966273"],"articleUrls":["https://www.electriceyerock.com/2014/09/malted-milk-cite-de-la-musique-paris_4.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mammoth","slug":"mammoth","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["7113763137758752286","5007458594618480719","6619553090665931604","5116080140774464053","3019747543026428010"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7113763137758752286","5007458594618480719"],"articleUrls":["https://www.electriceyerock.com/2026/07/mammoth-accor-arena-paris-july-3rd-2026.html","https://www.electriceyerock.com/2026/07/mammoth-accor-arena-paris-july-1st-2026.html","https://www.electriceyerock.com/2024/04/mammoth-wvh-zenith-paris-april-29th-2024.html","https://www.electriceyerock.com/2023/03/listen-to-mammoth-wvhs-new-song-here.html","https://www.electriceyerock.com/2022/11/mammoth-wvh-palais-des-sports-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mammoth WVH","slug":"mammoth-wvh","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6619553090665931604","5116080140774464053","3019747543026428010"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6619553090665931604","3019747543026428010"],"articleUrls":["https://www.electriceyerock.com/2024/04/mammoth-wvh-zenith-paris-april-29th-2024.html","https://www.electriceyerock.com/2023/03/listen-to-mammoth-wvhs-new-song-here.html","https://www.electriceyerock.com/2022/11/mammoth-wvh-palais-des-sports-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Manowar","slug":"manowar","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8874630881333853402"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-manowar-final-battle-i.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Marcus King","slug":"marcus-king","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["35986851620332117","7845370898917560189"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["35986851620332117","7845370898917560189"],"articleUrls":["https://www.electriceyerock.com/2024/11/marcus-king-bataclan-paris-november-3rd.html","https://www.electriceyerock.com/2023/03/marcus-king-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Marcus Miller","slug":"marcus-miller","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4878872414487134882"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4878872414487134882"],"articleUrls":["https://www.electriceyerock.com/2015/04/marcus-miller-olympia-paris-april-13.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Marduk","slug":"marduk","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["135682094475547981","6545487266749727562","5273518328769851896","6086752628745122039","3617371547387012432"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["135682094475547981","6545487266749727562","6086752628745122039"],"articleUrls":["https://www.electriceyerock.com/2026/06/marduk-hellfest-clisson-june-21st-2026.html","https://www.electriceyerock.com/2026/02/marduk-elysee-montmartre-paris-february.html","https://www.electriceyerock.com/2025/10/mayhem-marduk-and-immolation-join.html","https://www.electriceyerock.com/2025/02/marduk-la-machine-du-moulin-rouge-paris.html","https://www.electriceyerock.com/2025/01/black-metal-legends-marduk-to-bring.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Maren Morris","slug":"maren-morris","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["435299019129800176","2398370896291689282","459032011400883919"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["435299019129800176"],"articleUrls":["https://www.electriceyerock.com/2025/11/maren-morris-le-trianon-paris-november.html","https://www.electriceyerock.com/2025/07/maren-morris-returns-to-paris-nov-13-at.html","https://www.electriceyerock.com/2019/03/album-review-maren-morris-girl.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Marillion","slug":"marillion","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["6424740744677579566","5470235059728414739","4164336143821318795","106093189903637830"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4164336143821318795","106093189903637830"],"articleUrls":["https://www.electriceyerock.com/2026/08/watch-hackett-rotherys-red-dragon-and.html","https://www.electriceyerock.com/2023/12/fridays-playlist-2023-concerts.html","https://www.electriceyerock.com/2023/11/marillion-trianon-paris-november-13th.html","https://www.electriceyerock.com/2022/10/marillion-zenith-paris-october-23rd-2022.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Marilyn Manson","slug":"marilyn-manson","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["169070298113208376"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/04/marilyn-manson-returns-to-paris-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Marvin Gaye","slug":"marvin-gaye","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2242047459592231801"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-marvin-gaye-youre-man.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Massacre","slug":"massacre","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4897045809107723542","6030936165926412533"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6030936165926412533"],"articleUrls":["https://www.electriceyerock.com/2025/08/morbidfest-2025-brings-extreme-metal.html","https://www.electriceyerock.com/2015/02/massacre-maison-des-arts-creteil.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Massive Attack","slug":"massive-attack","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3013852372465464764"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3013852372465464764"],"articleUrls":["https://www.electriceyerock.com/2025/06/massive-attack-le-zenith-paris-june-9th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Massive Wagons","slug":"massive-wagons","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["5997657117597637715","4805287868420286253","6402046633276721011"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5997657117597637715"],"articleUrls":["https://www.electriceyerock.com/2025/12/massive-wagons-backstage-by-mill-paris.html","https://www.electriceyerock.com/2025/12/massive-wagons-conversation-with-barry.html","https://www.electriceyerock.com/2025/07/massive-wagons-will-roll-into-paris-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mastodon","slug":"mastodon","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":["Brent Hinds"],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":6,"articleIds":["5630650432348165215","117986964281958032","7470270611823878128","7939235885951446225","5345421111066808879","2970265890765326672"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2970265890765326672"],"articleUrls":["https://www.electriceyerock.com/2026/09/ozzys-final-goodbye-comes-to-big-screen.html","https://www.electriceyerock.com/2026/06/listen-to-mastodons-tribute-to-brent.html","https://www.electriceyerock.com/2025/08/former-mastodon-guitarist-brent-hinds.html","https://www.electriceyerock.com/2025/03/brent-hinds-departs-mastodon-after-25.html","https://www.electriceyerock.com/2025/02/black-sabbath-reunites-again.html","https://www.electriceyerock.com/2022/06/mastodon-salle-pleyel-paris-june-7th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mathias Lattin","slug":"mathias-lattin","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8458818593345571299"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8458818593345571299"],"articleUrls":["https://www.electriceyerock.com/2025/11/mathias-lattin-la-cigale-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mathieu des Longchamps","slug":"mathieu-des-longchamps","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7741074745662074116"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7741074745662074116"],"articleUrls":["https://www.electriceyerock.com/2024/01/mathieu-des-longchamps-la-cigale-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Matt Berninger","slug":"matt-berninger","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7744790158620951215","2254632370638521908"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7744790158620951215"],"articleUrls":["https://www.electriceyerock.com/2025/09/matt-berninger-elysee-montmartre-paris.html","https://www.electriceyerock.com/2025/08/matt-berninger-returns-to-paris-new.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mavis Staples","slug":"mavis-staples","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7795491402012668946"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-mavis-staples-we-get-by.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Max Darmon","slug":"max-darmon","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4586460738405857346"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4586460738405857346"],"articleUrls":["https://www.electriceyerock.com/2023/06/max-darmon-cafe-de-la-danse-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mayday Parade","slug":"mayday-parade","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1572804715146666294"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1572804715146666294"],"articleUrls":["https://www.electriceyerock.com/2024/01/mayday-parade-bataclan-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mayhem","slug":"mayhem","aliases":[],"alternateSpellings":[],"members":["Attila Csihar"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":4,"articleIds":["4432062965152404256","5273518328769851896","2702510854733369571","3345923602393911710"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4432062965152404256","3345923602393911710"],"articleUrls":["https://www.electriceyerock.com/2026/02/mayhem-elysee-montmartre-paris-february.html","https://www.electriceyerock.com/2025/10/mayhem-marduk-and-immolation-join.html","https://www.electriceyerock.com/2025/07/attila-csihar-and-iggor-cavalera-team.html","https://www.electriceyerock.com/2024/12/mayhem-bataclan-paris-december-4th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Megadeth","slug":"megadeth","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["7564009698465708036","1251632869922327269","1192519423230597107","1129037568768135500","4899891289179715882"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1251632869922327269","4899891289179715882"],"articleUrls":["https://www.electriceyerock.com/2026/08/megadeth-to-headline-metal-extravaganza.html","https://www.electriceyerock.com/2026/06/megadeth-hellfest-clisson-june-20th-2026.html","https://www.electriceyerock.com/2026/01/album-review-megadeth-megadeth.html","https://www.electriceyerock.com/2025/10/the-new-megadeth-video-is-here.html","https://www.electriceyerock.com/2024/06/megadeth-le-zenith-paris-june-19th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Megan Moroney","slug":"megan-moroney","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5502054405413095650"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5502054405413095650"],"articleUrls":["https://www.electriceyerock.com/2026/09/megan-moroney-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Meghan Parnell \u0026 Dave Barnes from Bywater Call","slug":"meghan-parnell-dave-barnes-from-bywater-call","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3707567466304177860"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/02/meghan-parnell-dave-barnes-from-bywater.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Melvin Taylor","slug":"melvin-taylor","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4057658337119911899"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4057658337119911899"],"articleUrls":["https://www.electriceyerock.com/2019/05/melvin-taylor-pan-piper-paris-may-25th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mereki","slug":"mereki","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8816335010906596541"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8816335010906596541"],"articleUrls":["https://www.electriceyerock.com/2024/10/mereki-la-maroquinerie-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Metal - Diabolus In Musica","slug":"metal-diabolus-in-musica","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1487827650377782818"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1487827650377782818"],"articleUrls":["https://www.electriceyerock.com/2024/07/metal-diabolus-in-musica.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Metallica","slug":"metallica","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["5630650432348165215","5345421111066808879","8057084301440051790","6235124858684994271","6253673180231839360"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8057084301440051790","6235124858684994271","6253673180231839360"],"articleUrls":["https://www.electriceyerock.com/2026/09/ozzys-final-goodbye-comes-to-big-screen.html","https://www.electriceyerock.com/2025/02/black-sabbath-reunites-again.html","https://www.electriceyerock.com/2023/05/metallica-stade-de-france-saint-denis.html","https://www.electriceyerock.com/2023/05/metallica-stade-de-france-paris-may.html","https://www.electriceyerock.com/2017/09/metallica-accorhotels-arena-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Method of Defiance","slug":"method-of-defiance","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2641889386035751609"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2641889386035751609"],"articleUrls":["https://www.electriceyerock.com/2020/02/method-of-defiance-salle-jacques-brel.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Michael Marcagi","slug":"michael-marcagi","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["1756858588518487552","4122957464807603373","7783760171903564804"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1756858588518487552","7783760171903564804"],"articleUrls":["https://www.electriceyerock.com/2026/01/michael-marcagi-la-maroquinerie-paris.html","https://www.electriceyerock.com/2025/06/michael-marcagi-midwest-kid-in-paris.html","https://www.electriceyerock.com/2025/05/michael-marcagi-adidas-arena-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Michael Schenker","slug":"michael-schenker","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["318162725635530265","4625933225100025348"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["318162725635530265"],"articleUrls":["https://www.electriceyerock.com/2026/02/michael-schenker-le-trianon-paris.html","https://www.electriceyerock.com/2025/09/michael-schenker-to-celebrate-his-ufo.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Midnight Oil","slug":"midnight-oil","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2907299416384097886"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2907299416384097886"],"articleUrls":["https://www.electriceyerock.com/2017/07/midnight-oil-olympia-paris-july-25th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mike Stern","slug":"mike-stern","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4596218272023988565"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4596218272023988565"],"articleUrls":["https://www.electriceyerock.com/2015/04/mike-stern-new-morning-paris-april-13.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mike Tramp","slug":"mike-tramp","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2934447624451482614"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2934447624451482614"],"articleUrls":["https://www.electriceyerock.com/2024/11/mike-tramp-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mikkey Dee","slug":"mikkey-dee","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2016262289640600608","5325042798496226743"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5325042798496226743"],"articleUrls":["https://www.electriceyerock.com/2026/06/mikkey-dee-friends-play-motorhead.html","https://www.electriceyerock.com/2019/04/alabama-bar-grand-opening-aprils-12th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mikkey Dee \u0026 Friends play Motörhead","slug":"mikkey-dee-friends-play-motorhead","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2016262289640600608"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/06/mikkey-dee-friends-play-motorhead.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Militarie Gun","slug":"militarie-gun","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6802673014952990492","4134777209771515410"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6802673014952990492"],"articleUrls":["https://www.electriceyerock.com/2026/02/militarie-gun-la-maroquinerie-paris.html","https://www.electriceyerock.com/2025/09/militarie-gun-in-paris-in-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mimi Barks","slug":"mimi-barks","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3964454616000733615"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3964454616000733615"],"articleUrls":["https://www.electriceyerock.com/2026/06/mimi-barks-nouveau-casino-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mogwai","slug":"mogwai","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4933254026652259376"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-mogwai-bad-fire.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mondial du Tatouage","slug":"mondial-du-tatouage","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["1873072782694013076","497807291216761012","3970131694976104494","8072057726927151075"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1873072782694013076","8072057726927151075"],"articleUrls":["https://www.electriceyerock.com/2026/01/mondial-du-tatouage-grande-halle-de-la.html","https://www.electriceyerock.com/2026/01/the-paris-tattoo-planetarium-will-hold.html","https://www.electriceyerock.com/2025/11/napalm-death-at-paris-tattoo-fest-in.html","https://www.electriceyerock.com/2025/02/mondial-du-tatouage-grande-halle-de-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"MonoNeon","slug":"mononeon","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["1887333461601402275","1908402188566888045","4253062553459285019"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1887333461601402275","1908402188566888045"],"articleUrls":["https://www.electriceyerock.com/2024/11/mononeon-alhambra-paris-november-25th.html","https://www.electriceyerock.com/2023/01/mononeon-badaboum-paris-january-24th.html","https://www.electriceyerock.com/2022/09/scary-goldings-feat-john-scofield.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"MonoNeon \u0026 Louis Cole","slug":"mononeon-louis-cole","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4253062553459285019"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2022/09/scary-goldings-feat-john-scofield.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Monster Truck","slug":"monster-truck","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3366044935940428596"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3366044935940428596"],"articleUrls":["https://www.electriceyerock.com/2017/06/monster-truck-accorhotels-arena-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Monty Alexander","slug":"monty-alexander","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["9108689668210977804","1848550250756678869"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1848550250756678869"],"articleUrls":["https://www.electriceyerock.com/2026/09/album-review-monty-alexander-jamarican.html","https://www.electriceyerock.com/2026/08/monty-alexander-birdland-nyc-august.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Morbid Angel","slug":"morbid-angel","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["David Vincent"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["5000929518503021410","6171744279621653866"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/morbidfest-2026-line-up-announced.html","https://www.electriceyerock.com/2025/11/an-interview-with-david-vincent-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Morcheeba","slug":"morcheeba","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2517952515550074105"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/03/morcheeba-returns-with-new-album-and.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Morrissey","slug":"morrissey","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["8251751456293931944","1646119964606994164","7098620415654595839"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8251751456293931944","7098620415654595839"],"articleUrls":["https://www.electriceyerock.com/2025/06/morrissey-le-zenith-paris-june-15th-2025.html","https://www.electriceyerock.com/2025/02/morrissey-returns-to-paris-next-june.html","https://www.electriceyerock.com/2023/03/morrissey-salle-pleyel-paris-march-8th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mothica","slug":"mothica","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7620772252316443435"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7620772252316443435"],"articleUrls":["https://www.electriceyerock.com/2023/12/mothica-la-cigale-paris-december-5th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Motionless in White","slug":"motionless-in-white","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8696518255131311929"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8696518255131311929"],"articleUrls":["https://www.electriceyerock.com/2023/06/motionless-in-white-accor-arena-pairs.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mouth Culture","slug":"mouth-culture","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5866804261018471819","4554217262643014206"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5866804261018471819"],"articleUrls":["https://www.electriceyerock.com/2026/02/mouth-culture-le-hasard-ludique-paris.html","https://www.electriceyerock.com/2026/02/win-2-tickets-to-see-mouth-culture-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mr. Big","slug":"mr-big","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8874628355267008692"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8874628355267008692"],"articleUrls":["https://www.electriceyerock.com/2024/03/mr-big-bataclan-paris-march-26th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"MRCY","slug":"mrcy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5820704188639620118"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5820704188639620118"],"articleUrls":["https://www.electriceyerock.com/2026/02/mrcy-le-trianon-paris-february-14th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ms. Lauryn Hill","slug":"ms-lauryn-hill","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1284261799996561400"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1284261799996561400"],"articleUrls":["https://www.electriceyerock.com/2014/09/ms-lauryn-hill-zenith-paris-september.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Mudhoney","slug":"mudhoney","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5444872147852272773"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5444872147852272773"],"articleUrls":["https://www.electriceyerock.com/2024/09/mudhoney-trabendo-paris-september-3rd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Murray Head","slug":"murray-head","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["7274247106568454519","2363258718463076070","7746978182417971678"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7274247106568454519","7746978182417971678"],"articleUrls":["https://www.electriceyerock.com/2026/03/murray-head-olympia-paris-march-5th-2026.html","https://www.electriceyerock.com/2025/03/murray-head-to-celebrate-80th-birthday.html","https://www.electriceyerock.com/2021/12/murray-head-olympia-paris-december-8th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Musée de la Musique","slug":"musee-de-la-musique","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5956057993592769065"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5956057993592769065"],"articleUrls":["https://www.electriceyerock.com/2020/10/musee-de-la-musique-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Myrkur","slug":"myrkur","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6453941503420272646"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6453941503420272646"],"articleUrls":["https://www.electriceyerock.com/2016/11/myrkur-le-trianon-paris-november-22nd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Nails","slug":"nails","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["941237716104880962"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["941237716104880962"],"articleUrls":["https://www.electriceyerock.com/2026/03/nails-le-zenith-paris-march-24th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Napalm Death","slug":"napalm-death","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["2283109314976078958","8860365014610725696","497807291216761012","3970131694976104494","4677787757479673655"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2283109314976078958","8860365014610725696","4677787757479673655"],"articleUrls":["https://www.electriceyerock.com/2026/06/napalm-death-hellfest-clisson-june-21st.html","https://www.electriceyerock.com/2026/01/napalm-death-tattoo-planetarium-paris.html","https://www.electriceyerock.com/2026/01/the-paris-tattoo-planetarium-will-hold.html","https://www.electriceyerock.com/2025/11/napalm-death-at-paris-tattoo-fest-in.html","https://www.electriceyerock.com/2023/02/napalm-death-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Nas","slug":"nas","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2181305668310907384"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2181305668310907384"],"articleUrls":["https://www.electriceyerock.com/2024/11/nas-le-zenith-paris-november-7th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Neal Black \u0026 the Healers","slug":"neal-black-the-healers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9155184363543111955"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2022/05/neal-black-healers-jazz-club-etoile.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Neal Morse Band","slug":"neal-morse-band","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3672796793371468597"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3672796793371468597"],"articleUrls":["https://www.electriceyerock.com/2022/06/neal-morse-band-trianon-paris-june-4th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Neal Morse \u0026 The Resonance","slug":"neal-morse-the-resonance","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["305693298007253680"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/06/neal-morse-resonance-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ned Evett","slug":"ned-evett","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8672716534140153272"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8672716534140153272"],"articleUrls":["https://www.electriceyerock.com/2025/06/ned-evett-palais-des-congres-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Neil Hannon","slug":"neil-hannon","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8043852669438250172"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/05/neil-hannon-is-bringing-divine-comedy.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Neil Young and the Chrome Hearts","slug":"neil-young-and-the-chrome-hearts","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1466312016265681285"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/06/album-review-neil-young-and-chrome.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"New Years Day","slug":"new-years-day","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3204629285535489414"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3204629285535489414"],"articleUrls":["https://www.electriceyerock.com/2025/01/new-years-day-les-etoiles-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Nick Lowe","slug":"nick-lowe","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2948778618798242372"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-nick-lowe-love.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Nick Mason","slug":"nick-mason","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Nick Mason's Saucerful of Secrets","Pink Floyd"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["953699039614740564"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2022/06/nick-masons-saucerful-of-secrets-le.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Nick Mason's Saucerful of Secrets","slug":"nick-mason-s-saucerful-of-secrets","aliases":["Nick Mason’s Saucerful of Secrets","Saucerful of Secrets"],"alternateSpellings":[],"members":["Nick Mason"],"formerMembers":[],"associatedActs":["Pink Floyd"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["953699039614740564"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["953699039614740564"],"articleUrls":["https://www.electriceyerock.com/2022/06/nick-masons-saucerful-of-secrets-le.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Nightwish","slug":"nightwish","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3077772750433674205"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3077772750433674205"],"articleUrls":["https://www.electriceyerock.com/2018/11/nightwish-accorhotels-arena-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Nile Rodgers \u0026 Chic","slug":"nile-rodgers-chic","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3588529080695857933"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2024/07/nile-rodgers-chic-la-seine-musicale.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"North Mississippi Allstars","slug":"north-mississippi-allstars","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["958396269745554809"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["958396269745554809"],"articleUrls":["https://www.electriceyerock.com/2014/06/north-mississippi-allstars-bataclan.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"O.R.K.","slug":"o-r-k","aliases":[],"alternateSpellings":[],"members":["Pat Mastelotto"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":4,"articleIds":["6790535469227330804","6926407168340504258","2172863284310974577","6600157390408490823"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6790535469227330804","6926407168340504258"],"articleUrls":["https://www.electriceyerock.com/2023/04/ork-osullivans-backstage-by-mill-paris.html","https://www.electriceyerock.com/2019/03/ork-petit-bain-paris-march-17th-2019.html","https://www.electriceyerock.com/2019/03/6-questions-with-pat-mastelotto-from.html","https://www.electriceyerock.com/2019/02/album-review-ork-ramagehead.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Oasis","slug":"oasis","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5921545540201901800","6315644562550537958"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/here-we-go-oasis-announces-2027-tour.html","https://www.electriceyerock.com/2026/09/oasis-teases-paris-return.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Obituary","slug":"obituary","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["6002956214474150102","2872941085338459794","1266783852790609864","3214125785147217124"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2024/11/obituary-cabaret-sauvage-paris-november.html","https://www.electriceyerock.com/2024/10/obituary-le-zenith-paris-october-30th.html","https://www.electriceyerock.com/2023/02/obituary-olympia-paris-february-1st-2023.html","https://www.electriceyerock.com/2015/01/obituary-divan-du-monde-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Obscura","slug":"obscura","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["752717331627828553"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["752717331627828553"],"articleUrls":["https://www.electriceyerock.com/2026/06/obscura-hellfest-clisson-june-20th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ocean Grove","slug":"ocean-grove","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["918251889647245635"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["918251889647245635"],"articleUrls":["https://www.electriceyerock.com/2026/03/ocean-grove-olympia-paris-march-15th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Old Man's Child","slug":"old-man-s-child","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5067616286948254780"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5067616286948254780"],"articleUrls":["https://www.electriceyerock.com/2026/06/old-mans-child-hellfest-clisson-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Opeth","slug":"opeth","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["3370528218160896550","7862455767615482243","7585512112430171734"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3370528218160896550","7862455767615482243","7585512112430171734"],"articleUrls":["https://www.electriceyerock.com/2026/06/opeth-hellfest-clisson-june-19th-2026.html","https://www.electriceyerock.com/2018/06/opeth-download-paris-june-15the-2018.html","https://www.electriceyerock.com/2016/11/opeth-le-trianon-paris-november-22nd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Oranssi Pazuzu","slug":"oranssi-pazuzu","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8718292862472502427","6077129048719759732"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6077129048719759732"],"articleUrls":["https://www.electriceyerock.com/2026/09/oranssi-pazuzu-return-to-paris-in.html","https://www.electriceyerock.com/2026/06/oranssi-pazuzu-hellfest-clisson-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"OsamaSon","slug":"osamason","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1454030716396644761"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1454030716396644761"],"articleUrls":["https://www.electriceyerock.com/2026/09/osamason-bataclan-paris-septembre-18th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Osees","slug":"osees","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8404072457259122373"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8404072457259122373"],"articleUrls":["https://www.electriceyerock.com/2025/05/osees-cabaret-sauvage-paris-may-15th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Osi and the Jupiter","slug":"osi-and-the-jupiter","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1902695762614546399"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/05/osi-and-jupiter-at-les-etoiles-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Our Native Daughters","slug":"our-native-daughters","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Rhiannon Giddens"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["2179480178320191860"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/02/album-review-our-native-daughters-songs.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Overkill","slug":"overkill","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5740307166289263160"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5740307166289263160"],"articleUrls":["https://www.electriceyerock.com/2023/04/overkill-trabendo-paris-april-26th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ozzy Osbourne","slug":"ozzy-osbourne","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":8,"articleIds":["5630650432348165215","2359534297631016539","7568299591520638969","8387078373366448898","4963184224119166336","5345421111066808879","8651833606385881831","4070072627371254197"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4070072627371254197"],"articleUrls":["https://www.electriceyerock.com/2026/09/ozzys-final-goodbye-comes-to-big-screen.html","https://www.electriceyerock.com/2026/06/hellfest-tribute-to-ozzy-osbourne-video.html","https://www.electriceyerock.com/2025/07/fridays-playlist-rip-ozzy-osbourne.html","https://www.electriceyerock.com/2025/07/ozzy-osbourne-1948-2025.html","https://www.electriceyerock.com/2025/07/rip-ozzy.html","https://www.electriceyerock.com/2025/02/black-sabbath-reunites-again.html","https://www.electriceyerock.com/2022/09/ozzy-osbourne-patient-number-nine.html","https://www.electriceyerock.com/2018/06/ozzy-osbourne-download-paris-june-15th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Paerish","slug":"paerish","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2176848230263606217"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2176848230263606217"],"articleUrls":["https://www.electriceyerock.com/2025/10/paerish-le-forum-vaureal-october-3rd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Papa Roach","slug":"papa-roach","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["495853143677981490","3044801337960034451"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["495853143677981490"],"articleUrls":["https://www.electriceyerock.com/2026/06/papa-roach-hellfest-clisson-june-18th.html","https://www.electriceyerock.com/2025/01/papa-roach-to-infest-paris-on-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Papangu","slug":"papangu","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1664759816246187865"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1664759816246187865"],"articleUrls":["https://www.electriceyerock.com/2026/08/papangu-le-klub-paris-august-21st-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Parchman Prison Prayer","slug":"parchman-prison-prayer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8268238552336314681"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-parchment-prison-prayer.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Parfum Noir","slug":"parfum-noir","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1476683822092715016"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1476683822092715016"],"articleUrls":["https://www.electriceyerock.com/2026/04/parfum-noir-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Paris Jackson","slug":"paris-jackson","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1127478432676897812","2443780340118396514"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2443780340118396514"],"articleUrls":["https://www.electriceyerock.com/2026/08/paris-jackson-in-paris-in-fall.html","https://www.electriceyerock.com/2022/03/paris-jackson-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Patrick Rondat","slug":"patrick-rondat","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["303898491177059921","651349634159953891"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["303898491177059921"],"articleUrls":["https://www.electriceyerock.com/2026/04/patrick-rondat-la-maroquinerie-paris.html","https://www.electriceyerock.com/2025/06/patrick-rondat-to-shred-at-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Patristic","slug":"patristic","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8556668032802695274"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8556668032802695274"],"articleUrls":["https://www.electriceyerock.com/2026/03/patristic-petit-bain-paris-march-25th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Patti Smith","slug":"patti-smith","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8383799708265909921"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8383799708265909921"],"articleUrls":["https://www.electriceyerock.com/2019/08/patti-smith-olympia-paris-august-27th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Patty Griffin","slug":"patty-griffin","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7386175556759659660"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-patty-griffin-patty-griffin.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Paul McCartney","slug":"paul-mccartney","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":6,"articleIds":["2320570836049214833","7529626689984440245","4884946077021272801","4767992535072974435","311406651220854802","2800623550643988046"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["311406651220854802","2800623550643988046"],"articleUrls":["https://www.electriceyerock.com/2026/03/new-paul-mccartney-album-announced.html","https://www.electriceyerock.com/2020/11/fridays-playlist-awesome-beatles-cover.html","https://www.electriceyerock.com/2020/11/fridays-playlist-awesome-beatles-covers.html","https://www.electriceyerock.com/2020/10/fridays-playlist-awesome-beatles-covers.html","https://www.electriceyerock.com/2018/11/paul-mccartney-la-defense-arena-paris.html","https://www.electriceyerock.com/2015/06/paul-mccartney-stade-de-france-st-denis.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Pere Ubu","slug":"pere-ubu","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6869406512059463906"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6869406512059463906"],"articleUrls":["https://www.electriceyerock.com/2016/04/pere-ubu-le-point-fmr-paris-april-7th_7.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Peter Hook \u0026 The Light","slug":"peter-hook-the-light","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7172958485360427226","8154574861024207518"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/peter-hook-light-peter-hook-light-bring.html","https://www.electriceyerock.com/2025/03/peter-hook-light-elysee-montmartre.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Pink Balls Sister","slug":"pink-balls-sister","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6680970813435794446"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6680970813435794446"],"articleUrls":["https://www.electriceyerock.com/2026/07/pink-balls-sister-la-dame-de-canton.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Pink Monkey Birds","slug":"pink-monkey-birds","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Kid Congo Powers"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["4996563587352633649"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/10/kid-congo-and-pink-monkey-birds-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Pinky Pinky","slug":"pinky-pinky","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4118084166758775297"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/06/album-review-pinky-pinky-turkey-dinner.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Pixies","slug":"pixies","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6379233620449477881","7370373257934382715"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6379233620449477881"],"articleUrls":["https://www.electriceyerock.com/2024/03/pixies-olympia-paris-march-27th-2024.html","https://www.electriceyerock.com/2023/03/the-pixies-olympia-paris-march-15th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Play It Loud","slug":"play-it-loud","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7829326842414138496"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7829326842414138496"],"articleUrls":["https://www.electriceyerock.com/2019/08/play-it-loud-metropolitan-museum-of-art.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Plini","slug":"plini","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8916464660708434250"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8916464660708434250"],"articleUrls":["https://www.electriceyerock.com/2026/05/plini-le-trianon-paris-may-19th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Point Mort","slug":"point-mort","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5635874593005522014"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5635874593005522014"],"articleUrls":["https://www.electriceyerock.com/2026/06/point-mort-hellfest-clisson-june-19th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Popa Chubby","slug":"popa-chubby","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["7550535291629082499","3755524163522691070","4648068387740684559","8425485801655347107"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7550535291629082499","3755524163522691070","4648068387740684559","8425485801655347107"],"articleUrls":["https://www.electriceyerock.com/2024/03/popa-chubby-olympia-paris-march-17th.html","https://www.electriceyerock.com/2022/07/popa-chubby-cabaret-sauvage-paris-july.html","https://www.electriceyerock.com/2021/10/popa-chubby-olympia-paris-october-10th.html","https://www.electriceyerock.com/1996/12/popa-chubby-chicago-blues-new-york-city.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Poppy","slug":"poppy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9024104488092835330"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9024104488092835330"],"articleUrls":["https://www.electriceyerock.com/2026/03/poppy-olympia-paris-march-15th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Portal","slug":"portal","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2163142172542138919"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/06/portal-drag-paris-back-into-void-this.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Possessed","slug":"possessed","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"common_word","identityEvidence":[],"articleCount":3,"articleIds":["7284301784016382234","2693319550651092440","4897045809107723542"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7284301784016382234","2693319550651092440"],"articleUrls":["https://www.electriceyerock.com/2026/06/possessed-hellfest-clisson-june-21st.html","https://www.electriceyerock.com/2025/12/possessed-la-machine-du-moulin-rouge.html","https://www.electriceyerock.com/2025/08/morbidfest-2025-brings-extreme-metal.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Primal Fear","slug":"primal-fear","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8529346461815293349"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/03/primal-fear-return-to-paris-after-eight.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Primal Scream","slug":"primal-scream","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8659866150983803778"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8659866150983803778"],"articleUrls":["https://www.electriceyerock.com/2017/06/primal-scream-la-gaite-lyrique-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Prince","slug":"prince","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6457057854889587003"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6457057854889587003"],"articleUrls":["https://www.electriceyerock.com/2014/06/prince-zenith-paris-june-6th-2014.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Psychedelic Furs","slug":"psychedelic-furs","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1362808471337914277"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1362808471337914277"],"articleUrls":["https://www.electriceyerock.com/2017/08/psychedelic-furs-elysee-montmartre.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Psychedelic Porn Crumpets","slug":"psychedelic-porn-crumpets","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8292265656796098565"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8292265656796098565"],"articleUrls":["https://www.electriceyerock.com/2026/03/psychedelic-porn-crumpets-bataclan.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Psychic Graveyard","slug":"psychic-graveyard","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4680001767287246310"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4680001767287246310"],"articleUrls":["https://www.electriceyerock.com/2025/05/psychic-graveyard-cabaret-sauvage-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Public Enemy Radio","slug":"public-enemy-radio","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3150319714720866125"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3150319714720866125"],"articleUrls":["https://www.electriceyerock.com/2019/05/public-enemy-radio-accorhotels-arena.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Public House","slug":"public-house","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5324647690246208344"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5324647690246208344"],"articleUrls":["https://www.electriceyerock.com/2026/07/public-house-la-maroquinerie-paris-july.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Public Image Ltd.","slug":"public-image-ltd","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4305290486332651068"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4305290486332651068"],"articleUrls":["https://www.electriceyerock.com/2023/10/public-image-ltd-trianon-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Public Service Broadcasting","slug":"public-service-broadcasting","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2523760711754235364"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2523760711754235364"],"articleUrls":["https://www.electriceyerock.com/2025/11/public-service-broadcasting-alhambra.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Pulp","slug":"pulp","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6084571805660090427"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/06/album-review-pulp-more.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Pythies","slug":"pythies","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5510811359988627366"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5510811359988627366"],"articleUrls":["https://www.electriceyerock.com/2025/10/pythies-la-maroquinerie-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Q Lazzarus","slug":"q-lazzarus","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6821140633058525227"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/02/album-review-q-lazzarus-many-lives-of-q.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"QUEEN BEE","slug":"queen-bee","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["585624301904655831"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["585624301904655831"],"articleUrls":["https://www.electriceyerock.com/2026/07/queen-bee-bataclan-paris-july-26th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Queensrÿche","slug":"queensryche","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1965193256796018806","5980535586157484716"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1965193256796018806","5980535586157484716"],"articleUrls":["https://www.electriceyerock.com/2026/06/queensryche-hellfest-clisson-june-19th.html","https://www.electriceyerock.com/2025/02/queensryche-at-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rammstein","slug":"rammstein","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3017075242384995187"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-rammstein-rammstein.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Raphael Saadiq","slug":"raphael-saadiq","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["925276057525268500"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["925276057525268500"],"articleUrls":["https://www.electriceyerock.com/2019/10/raphael-saadiq-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Renaud","slug":"renaud","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":6,"articleIds":["1580108186450643925","3193678338922733540","5742806350415928630","8936115794068836505","8148178070063673120","7162705483818491789"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8936115794068836505","8148178070063673120","7162705483818491789"],"articleUrls":["https://www.electriceyerock.com/2026/09/renaud-son-concert-anniversaire-bientot.html","https://www.electriceyerock.com/2026/05/renaud-et-ses-invites-le-zenith-paris.html","https://www.electriceyerock.com/2025/11/renaud-annonce-trois-concerts-paris.html","https://www.electriceyerock.com/2020/10/renaud-putain-dexpo-la-cite-de-la.html","https://www.electriceyerock.com/2017/05/renaud-le-zenith-paris-may-20th-2017.html","https://www.electriceyerock.com/2016/10/renaud-zenith-paris-october-27-2016.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rhiannon Giddens","slug":"rhiannon-giddens","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Our Native Daughters","Carolina Chocolate Drops"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":7,"articleIds":["8207512140508742371","617211008258441786","9206221106692276338","1619567883905031094","5601868476386082780","8433241463329456956","5849253261480266950"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8207512140508742371","5601868476386082780"],"articleUrls":["https://www.electriceyerock.com/2026/09/rhiannon-giddens-l-alhambra-paris.html","https://www.electriceyerock.com/2026/08/album-review-rhiannon-giddens-hope-is.html","https://www.electriceyerock.com/2026/05/rhiannon-giddens-in-paris-in-fall.html","https://www.electriceyerock.com/2025/04/album-review-rhiannon-giddens-justin.html","https://www.electriceyerock.com/2024/02/rhiannon-giddens-maison-des-arts.html","https://www.electriceyerock.com/2023/12/december-22nd-2023-best-of-2023.html","https://www.electriceyerock.com/2019/12/rhiannon-giddens-francesco-turrisi-cafe.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rhiannon Giddens \u0026 Francesco Turrisi","slug":"rhiannon-giddens-francesco-turrisi","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5849253261480266950"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/12/rhiannon-giddens-francesco-turrisi-cafe.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rhiannon Giddens \u0026 Justin Robinson","slug":"rhiannon-giddens-justin-robinson","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1619567883905031094"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/04/album-review-rhiannon-giddens-justin.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Richard Bona/Alfredo Rodriguez Trio","slug":"richard-bona-alfredo-rodriguez-trio","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8250808478680218130"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8250808478680218130"],"articleUrls":["https://www.electriceyerock.com/2022/11/richard-bonaalfredo-rodriguez-trio.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Richard Marx","slug":"richard-marx","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4404941970199107069"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4404941970199107069"],"articleUrls":["https://www.electriceyerock.com/2022/09/richard-marx-alhambra-paris-september.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Richie Kotzen","slug":"richie-kotzen","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4324272061475764831","1107178132607246754"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1107178132607246754"],"articleUrls":["https://www.electriceyerock.com/2025/06/adrian-smith-richie-kotzen-in-paris.html","https://www.electriceyerock.com/2019/06/richie-kotzen-seine-musicale-boulogne.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ride","slug":"ride","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6213543105162032719","3638596583205067041","4963568173953223428"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6213543105162032719","4963568173953223428"],"articleUrls":["https://www.electriceyerock.com/2025/04/ride-le-trianon-paris-april-22nd-2025.html","https://www.electriceyerock.com/2025/04/ride-returns-to-paris-in-ten-days.html","https://www.electriceyerock.com/2022/12/ride-elyee-montmartre-paris-december.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ringo Starr","slug":"ringo-starr","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["313127878301500762","7529626689984440245","4884946077021272801","4767992535072974435"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-ringo-starr-look-up.html","https://www.electriceyerock.com/2020/11/fridays-playlist-awesome-beatles-cover.html","https://www.electriceyerock.com/2020/11/fridays-playlist-awesome-beatles-covers.html","https://www.electriceyerock.com/2020/10/fridays-playlist-awesome-beatles-covers.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rival Sons","slug":"rival-sons","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["5630650432348165215","722232391792229874","6273683431305424056","6867183966642460527"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6273683431305424056","6867183966642460527"],"articleUrls":["https://www.electriceyerock.com/2026/09/ozzys-final-goodbye-comes-to-big-screen.html","https://www.electriceyerock.com/2019/02/album-review-rival-sons-feral-roots.html","https://www.electriceyerock.com/2017/02/rival-sons-genting-arena-birmingham-uk.html","https://www.electriceyerock.com/2014/11/rival-sons-trianon-paris-november-11.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rob Zombie","slug":"rob-zombie","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6117499475469635466","3914977595287955056"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3914977595287955056"],"articleUrls":["https://www.electriceyerock.com/2025/10/rob-zombie-announces-new-album-check.html","https://www.electriceyerock.com/2019/06/rob-zombie-bataclan-paris-june-19th-2019.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Robert Jon \u0026 the Wreck","slug":"robert-jon-the-wreck","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["3586062407977535116","1621359244804023360","1370985177515169786","2081912647605774830","6139762136210137155"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/04/robert-john-wreck-alhambra-paris-april.html","https://www.electriceyerock.com/2024/11/a-conversation-with-robert-jon-burrison.html","https://www.electriceyerock.com/2024/11/robert-jon-wreck-trabendo-paris.html","https://www.electriceyerock.com/2023/02/robert-jon-wreck-la-maroquinerie-paris.html","https://www.electriceyerock.com/2021/09/robert-jon-wreck-les-etoiles-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Robert Plant","slug":"robert-plant","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["6600452230994921733","6228634709641810803","1216014023814883404","547039680779921405"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/07/robert-plant-announces-new-album-with.html","https://www.electriceyerock.com/2024/06/robert-plant-to-play-paris-in-fall.html","https://www.electriceyerock.com/2018/07/robert-plant-salle-pleyel-paris-july.html","https://www.electriceyerock.com/2014/06/robert-plant-sensational-space-shifters.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Robert Plant \u0026 the Sensational Space Shifters","slug":"robert-plant-the-sensational-space-shifters","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1216014023814883404","547039680779921405"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2018/07/robert-plant-salle-pleyel-paris-july.html","https://www.electriceyerock.com/2014/06/robert-plant-sensational-space-shifters.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Robin Trower","slug":"robin-trower","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3412734612401199469"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-robin-trower-coming-closer.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rock n' Roll Doctors","slug":"rock-n-roll-doctors","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8252886892193464166"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8252886892193464166"],"articleUrls":["https://www.electriceyerock.com/2025/03/rock-n-roll-doctors-quartier-general.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Roger Dean","slug":"roger-dean","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["37726129496199704"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["37726129496199704"],"articleUrls":["https://www.electriceyerock.com/2024/05/roger-dean-artwork-of-yes-salle-pleyel.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Roger Waters","slug":"roger-waters","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Pink Floyd"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["468752097242933592"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["468752097242933592"],"articleUrls":["https://www.electriceyerock.com/2023/05/roger-waters-accor-arena-paris-may-3rd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rolling Stones","slug":"rolling-stones","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":14,"articleIds":["8590369735103407303","4309324364434171160","7558133497062109430","8223495461643906193","5627431620676614447","4971213261583950940","4150677811369885457","352112205585716231","138781247809978800","461484123954871059","5699155883436583836","7600704829710541376","6738311452493419943","189464433969378974"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/05/ronnie-wood-at-olympia-with-imelda-may.html","https://www.electriceyerock.com/2026/05/the-rolling-stones-officially-share-new.html","https://www.electriceyerock.com/2025/12/the-rolling-stones-reportedly-scrap.html","https://www.electriceyerock.com/2025/01/these-are-rumored-tour-dates-for.html","https://www.electriceyerock.com/2023/10/listen-to-hackney-diamonds-new-album-by.html","https://www.electriceyerock.com/2022/07/the-rolling-stones-hippodrome-de.html","https://www.electriceyerock.com/2021/09/fridays-playlist-rhythm-in-peace.html","https://www.electriceyerock.com/2021/08/rhythm-in-peace-charlie-watts.html","https://www.electriceyerock.com/2019/08/fridays-playlist-children-of-stones.html","https://www.electriceyerock.com/2017/10/rolling-stones-u-arena-nanterre-october_25.html","https://www.electriceyerock.com/2017/10/rolling-stones-u-arena-nanterre-october_22.html","https://www.electriceyerock.com/2017/10/rolling-stones-u-arena-nanterre-october.html","https://www.electriceyerock.com/2016/12/rolling-stones-exhibitionism-industrie.html","https://www.electriceyerock.com/2014/06/rolling-stones-stade-de-france-saint.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ronboy","slug":"ronboy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1487964510972832961"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1487964510972832961"],"articleUrls":["https://www.electriceyerock.com/2025/09/ronboy-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ronnie Wood","slug":"ronnie-wood","aliases":["Ron Wood"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["The Rolling Stones","Faces","The Jeff Beck Group"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":8,"articleIds":["5630650432348165215","4580191959139692605","8590369735103407303","7558133497062109430","8223495461643906193","5627431620676614447","138781247809978800","6738311452493419943"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/ozzys-final-goodbye-comes-to-big-screen.html","https://www.electriceyerock.com/2026/09/ronnie-wood-and-his-band-featuring.html","https://www.electriceyerock.com/2026/05/ronnie-wood-at-olympia-with-imelda-may.html","https://www.electriceyerock.com/2025/12/the-rolling-stones-reportedly-scrap.html","https://www.electriceyerock.com/2025/01/these-are-rumored-tour-dates-for.html","https://www.electriceyerock.com/2023/10/listen-to-hackney-diamonds-new-album-by.html","https://www.electriceyerock.com/2019/08/fridays-playlist-children-of-stones.html","https://www.electriceyerock.com/2016/12/rolling-stones-exhibitionism-industrie.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ronnie Wood and his Band featuring Imelda May","slug":"ronnie-wood-and-his-band-featuring-imelda-may","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4580191959139692605"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/ronnie-wood-and-his-band-featuring.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rook Road","slug":"rook-road","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1540520846089045666"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1540520846089045666"],"articleUrls":["https://www.electriceyerock.com/2026/02/rook-road-le-trianon-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rosalie Cunningham","slug":"rosalie-cunningham","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8515585328025771664"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8515585328025771664"],"articleUrls":["https://www.electriceyerock.com/2022/06/rosalie-cunningham-la-maroquinerie.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rotten Sound","slug":"rotten-sound","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7998064599870156537"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7998064599870156537"],"articleUrls":["https://www.electriceyerock.com/2025/02/rotten-sound-mondial-du-tatouage-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Royal Blood","slug":"royal-blood","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1388763038165282254","341795797691608547"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["341795797691608547"],"articleUrls":["https://www.electriceyerock.com/2026/08/royal-blood-announce-new-album-listen.html","https://www.electriceyerock.com/2014/12/royal-blood-point-ephemere-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Royal Trux","slug":"royal-trux","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1263376807180641527"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-royal-trux-white-stuff.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rozedale","slug":"rozedale","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3647130363928688062"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3647130363928688062"],"articleUrls":["https://www.electriceyerock.com/2021/11/rozedale-new-morning-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Rufus Wainwright","slug":"rufus-wainwright","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2968351732647265138"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2968351732647265138"],"articleUrls":["https://www.electriceyerock.com/2026/03/rufus-wainwright-le-trianon-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Run Ronie Run","slug":"run-ronie-run","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8634511851285315494","3885865571629525118"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8634511851285315494","3885865571629525118"],"articleUrls":["https://www.electriceyerock.com/2024/12/run-ronie-run-elysee-montmartre-paris.html","https://www.electriceyerock.com/2024/03/run-ronie-run-backstage-by-mill-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Runaway Club","slug":"runaway-club","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8043816699054917345"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8043816699054917345"],"articleUrls":["https://www.electriceyerock.com/2026/04/runaway-club-alhambra-paris-april-24th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ry Cooder (feat. the Hamiltones)","slug":"ry-cooder-feat-the-hamiltones","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8896466334025707654"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2018/10/ry-cooder-feat-hamiltones-olympia-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ryan Adams","slug":"ryan-adams","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3023619841990523918"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3023619841990523918"],"articleUrls":["https://www.electriceyerock.com/2024/10/ryan-adams-bataclan-paris-october-3rd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sadus","slug":"sadus","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4503550340238071307"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4503550340238071307"],"articleUrls":["https://www.electriceyerock.com/2024/11/sadus-cabaret-sauvage-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Saint Agnes","slug":"saint-agnes","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8847729991535694178"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8847729991535694178"],"articleUrls":["https://www.electriceyerock.com/2024/02/saint-agnes-les-etoiles-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Saint Vitus","slug":"saint-vitus","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":["Scott \"Wino\" Weinrich"],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":3,"articleIds":["4258010137263665439","2476085617346995896","4183701701498254342"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2476085617346995896","4183701701498254342"],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-saint-vitus-saint-vitus.html","https://www.electriceyerock.com/2019/04/saint-vitus-le-petit-bain-paris-april.html","https://www.electriceyerock.com/2013/03/saint-vitus-la-maroquinerie-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sam Quealey","slug":"sam-quealey","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8927959433748866775"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8927959433748866775"],"articleUrls":["https://www.electriceyerock.com/2025/11/sam-quealey-accor-arena-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sammy Hagar \u0026 the Circle","slug":"sammy-hagar-the-circle","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3145649186410457460"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-sammy-hagar-circle-space.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sandra Nkaké","slug":"sandra-nkake","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6556568408014668795"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6556568408014668795"],"articleUrls":["https://www.electriceyerock.com/2017/06/sandra-nkake-la-maroquinerie-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sanguisugabogg","slug":"sanguisugabogg","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5443839990180601346"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5443839990180601346"],"articleUrls":["https://www.electriceyerock.com/2024/01/sanguisugabogg-petit-bain-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Satchvai Band","slug":"satchvai-band","aliases":[],"alternateSpellings":[],"members":["Joe Satriani","Steve Vai"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["3978641594581631474"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/06/the-satchvai-band-palais-des-congres.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Saxon","slug":"saxon","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":7,"articleIds":["3646227816958792310","6761206288601186130","3463737783574612359","7828597900472878431","8601567141336987278","1187246599756127249","3425731535692836192"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6761206288601186130","7828597900472878431","1187246599756127249","3425731535692836192"],"articleUrls":["https://www.electriceyerock.com/2026/09/saxon-summon-gods-of-thunder-for-25th.html","https://www.electriceyerock.com/2026/05/saxon-le-zenith-paris-may-17th-2026.html","https://www.electriceyerock.com/2025/06/saxon-to-play-entire-wheels-of-steel.html","https://www.electriceyerock.com/2022/12/saxon-trianon-paris-december-9th-2022.html","https://www.electriceyerock.com/2019/09/fridays-playlist-new-wave-of-british.html","https://www.electriceyerock.com/2018/10/saxon-bataclan-paris-october-15th-2018.html","https://www.electriceyerock.com/2016/11/saxon-le-trianon-paris-november-14th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Scary Goldings","slug":"scary-goldings","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4253062553459285019"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2022/09/scary-goldings-feat-john-scofield.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Scary Goldings feat. John Scofield","slug":"scary-goldings-feat-john-scofield","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4253062553459285019"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2022/09/scary-goldings-feat-john-scofield.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Scary Pockets","slug":"scary-pockets","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6309709787697516621"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6309709787697516621"],"articleUrls":["https://www.electriceyerock.com/2023/11/scary-pockets-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Schizophrenia","slug":"schizophrenia","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9104386191241284731"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9104386191241284731"],"articleUrls":["https://www.electriceyerock.com/2026/09/schizophrenia-la-machine-du-moulin.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Scour","slug":"scour","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6514650278473066283"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6514650278473066283"],"articleUrls":["https://www.electriceyerock.com/2026/06/scour-hellfest-clisson-june-21st-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Seal","slug":"seal","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4247757016225807454"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4247757016225807454"],"articleUrls":["https://www.electriceyerock.com/2023/09/seal-salle-pleyel-paris-september-19th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Seasick Steve","slug":"seasick-steve","aliases":["Seasick Sick"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6474223254171128913"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6474223254171128913"],"articleUrls":["https://www.electriceyerock.com/2014/12/seasick-sick-zebre-de-belleville-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Semblant","slug":"semblant","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1906926932432664792"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1906926932432664792"],"articleUrls":["https://www.electriceyerock.com/2025/01/semblant-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sepultura","slug":"sepultura","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["2875126126799512694","2702510854733369571","4890680990561064661"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2875126126799512694","4890680990561064661"],"articleUrls":["https://www.electriceyerock.com/2026/06/sepultura-hellfest-clisson-june-19th.html","https://www.electriceyerock.com/2025/07/attila-csihar-and-iggor-cavalera-team.html","https://www.electriceyerock.com/2024/10/sepultura-le-zenith-paris-october-30th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Shadow of Intent","slug":"shadow-of-intent","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["5864529424721613819","6826741685902330564","925533643887414350"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5864529424721613819","925533643887414350"],"articleUrls":["https://www.electriceyerock.com/2026/09/shadow-of-intent-la-machine-du-moulin.html","https://www.electriceyerock.com/2026/03/shadow-of-intent-coming-back-to-paris.html","https://www.electriceyerock.com/2026/02/shadow-of-intent-le-zenith-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Shakkalo","slug":"shakkalo","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8001189626099477363","7576999321486015556"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8001189626099477363","7576999321486015556"],"articleUrls":["https://www.electriceyerock.com/2026/05/shakkalo-larchipel-paris-may-20th-2026.html","https://www.electriceyerock.com/2026/05/shakkalo-la-maroquinerie-paris-may-4th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sheila E.","slug":"sheila-e","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":["Funk","R\u0026B","Pop"],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist identity/genre"],"articleCount":1,"articleIds":["8824823326756062082"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/06/time-to-bailar-sheila-e-to-turn-up-heat.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Shonen Knife","slug":"shonen-knife","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6676676226675888797"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6676676226675888797"],"articleUrls":["https://www.electriceyerock.com/2023/04/shonen-knife-petit-bain-paris-april-7th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Shooter Jennings","slug":"shooter-jennings","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["592334284243970232"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["592334284243970232"],"articleUrls":["https://www.electriceyerock.com/2019/09/shooter-jennings-trabendo-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sigur Rós","slug":"sigur-ros","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8320737288114921358"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/04/album-review-sigur-ros-22-lunar-halo.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Simon McBride","slug":"simon-mcbride","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4883255037824671447"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4883255037824671447"],"articleUrls":["https://www.electriceyerock.com/2025/07/simon-mcbride-le-zenith-paris-july-10th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Simple Minds","slug":"simple-minds","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["4735413006420741767","8690793191467125810","7684874170929927555"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8690793191467125810","7684874170929927555"],"articleUrls":["https://www.electriceyerock.com/2026/09/simple-minds-announce-new-album-and.html","https://www.electriceyerock.com/2024/04/simple-minds-zenith-paris-april-18th.html","https://www.electriceyerock.com/2022/05/simple-minds-la-seine-musicale-boulogne.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Simple Plan","slug":"simple-plan","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["5663728455277355545","7011001846009085407","4805434841715920754","8920245158921729825"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4805434841715920754","8920245158921729825"],"articleUrls":["https://www.electriceyerock.com/2026/09/simple-plan-headlining-accor-arena-next.html","https://www.electriceyerock.com/2026/09/fridays-playlist-mtv-bubblegum-punk.html","https://www.electriceyerock.com/2026/08/simple-plan-capital-one-city-parks.html","https://www.electriceyerock.com/2024/01/simple-plan-bataclan-paris-january-18th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Simply Red","slug":"simply-red","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9050480564742566919"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9050480564742566919"],"articleUrls":["https://www.electriceyerock.com/2022/11/simply-red-le-zenith-paris-november-6th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Six Feet Under","slug":"six-feet-under","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9166800051099508061"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9166800051099508061"],"articleUrls":["https://www.electriceyerock.com/2026/06/six-feet-under-hellfest-clisson-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Skunk Anansie","slug":"skunk-anansie","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["5154569846033004642","467799280343597649","4556172395225343012"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5154569846033004642"],"articleUrls":["https://www.electriceyerock.com/2026/05/skunk-anansie-le-zenith-paris-may-25th.html","https://www.electriceyerock.com/2026/01/garbage-and-skunk-anansie-in-paris-in.html","https://www.electriceyerock.com/2025/02/skunk-anansie-announce-new-album.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Skye \u0026 Ross","slug":"skye-ross","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7960268205263671450"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2016/10/skye-ross-from-morcheeba-elysee.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Skynd","slug":"skynd","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["671767642800541207","293224054782444096"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["671767642800541207"],"articleUrls":["https://www.electriceyerock.com/2026/04/skynd-la-machine-du-moulin-rouge-paris.html","https://www.electriceyerock.com/2025/08/skynds-to-slay-paris-on-upcoming-murder.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Slash feat. Myles Kennedy \u0026 The Conspirators","slug":"slash-feat-myles-kennedy-the-conspirators","aliases":["Slash feat. Myles Kennedy \u0026 the Conspirators"],"alternateSpellings":[],"members":["Slash","Myles Kennedy"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["8645067505329569502"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2024/04/slash-feat-myles-kennedy-conspirators.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Slipknot","slug":"slipknot","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2109114861817773335"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2109114861817773335"],"articleUrls":["https://www.electriceyerock.com/2024/12/slipknot-accor-arena-paris-december.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Smith/Kotzen","slug":"smith-kotzen","aliases":[],"alternateSpellings":[],"members":["Adrian Smith","Richie Kotzen"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["6980513241988099372","3381412169032639041"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6980513241988099372"],"articleUrls":["https://www.electriceyerock.com/2026/02/smithkotzen-le-trianon-paris-february.html","https://www.electriceyerock.com/2025/04/album-review-smithkotzen-black.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Snow Patrol","slug":"snow-patrol","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5216158996832263860"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5216158996832263860"],"articleUrls":["https://www.electriceyerock.com/2025/01/snow-patrol-olympia-paris-january-30th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Social Distortion","slug":"social-distortion","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["302281547519125947","7909047564460051209"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["302281547519125947","7909047564460051209"],"articleUrls":["https://www.electriceyerock.com/2022/06/social-distortion-elysee-montmartre.html","https://www.electriceyerock.com/2015/04/social-distortion-bataclen-paris-april.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Soilwork","slug":"soilwork","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["583890166967519023"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["583890166967519023"],"articleUrls":["https://www.electriceyerock.com/2024/10/soilwork-zenith-paris-october-8th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Solace","slug":"solace","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1236032165753589625"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1236032165753589625"],"articleUrls":["https://www.electriceyerock.com/2026/05/solace-la-maroquinerie-paris-may-7th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Soledad Brothers","slug":"soledad-brothers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5633078248620373137","2267591400446005056"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/07/the-soledad-brothers-petit-bain-paris.html","https://www.electriceyerock.com/2026/07/the-soledad-brothers-return-for.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Solence","slug":"solence","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7740568340959390674"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7740568340959390674"],"articleUrls":["https://www.electriceyerock.com/2026/05/solence-la-maroquinerie-paris-may-6th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Songhoy Blues","slug":"songhoy-blues","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5079065015551799420","1501305695121582929"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1501305695121582929"],"articleUrls":["https://www.electriceyerock.com/2026/09/songhoy-blues-bring-heritage-to-la.html","https://www.electriceyerock.com/2017/06/songhoy-blues-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sonny Landreth","slug":"sonny-landreth","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6685372077905901333","5172148431294197093","4488577314972148020"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/eric-claptons-crossroads-guitar.html","https://www.electriceyerock.com/2026/09/sonny-landreth-returns-with-new-single.html","https://www.electriceyerock.com/2018/07/john-hiatt-gones-feat-sonny-landreth.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sortilège","slug":"sortilege","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2720731037302268678","3463737783574612359"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2720731037302268678"],"articleUrls":["https://www.electriceyerock.com/2026/05/sortilege-le-zenith-paris-may-17th-2026.html","https://www.electriceyerock.com/2025/06/saxon-to-play-entire-wheels-of-steel.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Southside Johnny","slug":"southside-johnny","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":["Rock","Blues Rock","Soul"],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist identity/genre"],"articleCount":2,"articleIds":["3986522359406602275","4571836268795178092"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/southside-johnny-has-retired-from.html","https://www.electriceyerock.com/2024/07/southside-johnny-la-cigale-paris-july.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Southside Johnny and The Asbury Jukes","slug":"southside-johnny-and-the-asbury-jukes","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4571836268795178092"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2024/07/southside-johnny-la-cigale-paris-july.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sparks","slug":"sparks","aliases":[],"alternateSpellings":[],"members":["Ron Mael","Russell Mael"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"common_word","identityEvidence":["Reviewed Electric Eye band identity","Reviewed Electric Eye artist relationship"],"articleCount":12,"articleIds":["4992112942617838312","1990071812697989870","4728586209145020703","6106580409643228693","3682990117707258946","1105820905426424553","7171048929493550285","4450861304364711389","9212820107173365955","9175932468505243993","5180464951490004401","2936049856022765427"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1105820905426424553","7171048929493550285","9175932468505243993","5180464951490004401","2936049856022765427"],"articleUrls":["https://www.electriceyerock.com/2026/08/watch-sparks-rock-en-seine-2026-set.html","https://www.electriceyerock.com/2026/08/the-first-live-album-by-sparks-is-here.html","https://www.electriceyerock.com/2026/06/sparks-to-release-live-album-on-august.html","https://www.electriceyerock.com/2026/04/rock-en-seines-full-line-up-revealed.html","https://www.electriceyerock.com/2025/10/listen-to-madder-sparks-first-ever-ep.html","https://www.electriceyerock.com/2025/06/sparks-salle-pleyel-paris-june-30th-2025.html","https://www.electriceyerock.com/2025/05/sparks-in-store-appearance-at-fnac-des.html","https://www.electriceyerock.com/2025/05/album-review-sparks-mad.html","https://www.electriceyerock.com/2025/01/sparks-announce-new-album-and-paris.html","https://www.electriceyerock.com/2023/06/sparks-le-grand-rex-paris-june-13th-2023.html","https://www.electriceyerock.com/2022/04/sparks-casino-de-paris-april-19th-2022.html","https://www.electriceyerock.com/2017/10/sparks-la-gaite-lyrique-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Spiders","slug":"spiders","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6606621953235366379","1799478818508834830"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1799478818508834830"],"articleUrls":["https://www.electriceyerock.com/2026/09/swedish-rock-invasion-hits-paris-with.html","https://www.electriceyerock.com/2014/05/spiders-batofar-paris-may-7-2014.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Spiritual Beggars","slug":"spiritual-beggars","aliases":[],"alternateSpellings":[],"members":["Michael Amott"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["1411312733353485993"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1411312733353485993"],"articleUrls":["https://www.electriceyerock.com/2016/04/spiritual-beggars-backstage-by-mill.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Spiritualized","slug":"spiritualized","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8070468360482005058"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8070468360482005058"],"articleUrls":["https://www.electriceyerock.com/2023/06/spiritualized-gaite-lyrique-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Spite House","slug":"spite-house","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5896029198791647475"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5896029198791647475"],"articleUrls":["https://www.electriceyerock.com/2026/02/spite-house-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Split Dogs","slug":"split-dogs","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7306422338914868853"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7306422338914868853"],"articleUrls":["https://www.electriceyerock.com/2025/10/split-dogs-le-trianon-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Spoon","slug":"spoon","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8838157005544928473"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8838157005544928473"],"articleUrls":["https://www.electriceyerock.com/2019/08/spoon-forest-hills-stadium-new-york-usa.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Squeeze","slug":"squeeze","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4868605012981576148","726482885166107083"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/squeeze-return-to-paris-for-bataclan.html","https://www.electriceyerock.com/2025/11/squeeze-in-paris-next-year.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Stanley Clarke","slug":"stanley-clarke","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6462224717822718747","5526710174405907803"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6462224717822718747","5526710174405907803"],"articleUrls":["https://www.electriceyerock.com/2019/04/stanley-clarke-la-seine-musicale.html","https://www.electriceyerock.com/2016/11/stanley-clarke-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Staples Jr. Singers","slug":"staples-jr-singers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["154654069650475047"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["154654069650475047"],"articleUrls":["https://www.electriceyerock.com/2023/01/staples-jr-singers-la-maroquinerie.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Starsailor","slug":"starsailor","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3371686919106903513","3544850039344262824"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3371686919106903513"],"articleUrls":["https://www.electriceyerock.com/2025/10/starsailor-trabendo-paris-october-8th.html","https://www.electriceyerock.com/2025/05/starsailor-return-to-paris-this-fall.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Steel Panther","slug":"steel-panther","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6630788861358676613"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6630788861358676613"],"articleUrls":["https://www.electriceyerock.com/2019/02/steel-panther-bataclan-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Stereophonics","slug":"stereophonics","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["7011108406091090145","964648608704473986","7083155018759266740","11011152456389078"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["964648608704473986"],"articleUrls":["https://www.electriceyerock.com/2025/10/stereophonics-cancel-tour-after-kelly.html","https://www.electriceyerock.com/2025/04/stereophonics-le-zenith-paris-april.html","https://www.electriceyerock.com/2025/04/album-review-stereophonics-make-em.html","https://www.electriceyerock.com/2025/04/stereophonics-to-return-to-paris-at-end.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Steve Hackett","slug":"steve-hackett","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Genesis Revisited","Genesis","The Musical Box"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":5,"articleIds":["6424740744677579566","268550696156353460","4567713664391688575","2986559290279888674","7833926848915439862"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["268550696156353460","2986559290279888674","7833926848915439862"],"articleUrls":["https://www.electriceyerock.com/2026/08/watch-hackett-rotherys-red-dragon-and.html","https://www.electriceyerock.com/2026/05/steve-hackett-salle-pleyel-paris-may.html","https://www.electriceyerock.com/2025/09/steve-hackett-returns-to-paris-with.html","https://www.electriceyerock.com/2023/04/steve-hackett-genesis-revisited-la.html","https://www.electriceyerock.com/2021/11/steve-hackett-genesis-revisited-salle.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Steve Hackett \u0026 Genesis Revisited","slug":"steve-hackett-genesis-revisited","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2986559290279888674","7833926848915439862"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/04/steve-hackett-genesis-revisited-la.html","https://www.electriceyerock.com/2021/11/steve-hackett-genesis-revisited-salle.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Steve Vai","slug":"steve-vai","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["6762678792352595545","2264143435206971623","5527864408487983336","6688351780588991041","5248723782043069241"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5248723782043069241"],"articleUrls":["https://www.electriceyerock.com/2026/09/joe-satriani-and-steve-vai-announce.html","https://www.electriceyerock.com/2026/08/a-different-beat-terry-bozzio-steps-in.html","https://www.electriceyerock.com/2025/12/beat-coming-to-paris-to-play-1980s-king.html","https://www.electriceyerock.com/2025/01/satchvai-band-announce-band-line-up.html","https://www.electriceyerock.com/2022/06/steve-vai-trianon-paris-june-13th-2022.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Stiff Little Fingers","slug":"stiff-little-fingers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7805940440734867430"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7805940440734867430"],"articleUrls":["https://www.electriceyerock.com/2014/11/stiff-little-fingers-batofar-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Stoned Jesus","slug":"stoned-jesus","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8685296987584619839"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8685296987584619839"],"articleUrls":["https://www.electriceyerock.com/2026/06/stoned-jesus-hellfest-clisson-june-19th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Stratovarius","slug":"stratovarius","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3584828553973909413"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3584828553973909413"],"articleUrls":["https://www.electriceyerock.com/2024/06/stratovarius-le-zenith-paris-june-19th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Stray Cats","slug":"stray-cats","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6694588705687969107"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/05/album-review-straycats-40.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Stream of Passion","slug":"stream-of-passion","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3865862052775394339"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3865862052775394339"],"articleUrls":["https://www.electriceyerock.com/2015/04/stream-of-passion-divan-du-monde-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Suede","slug":"suede","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4996627853424825754","4573684711798739333"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4996627853424825754"],"articleUrls":["https://www.electriceyerock.com/2026/03/suede-olympia-paris-march-16th-2026.html","https://www.electriceyerock.com/2025/09/suede-returns-to-paris-next-year-update.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Suffocation","slug":"suffocation","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":7,"articleIds":["891767457380904822","3679372925349122105","729252293515863738","8516309543507457940","4721961661219449034","7482153151242345190","8743592201649610626"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3679372925349122105","8516309543507457940","7482153151242345190","8743592201649610626"],"articleUrls":["https://www.electriceyerock.com/2025/03/catching-up-with-suffocation.html","https://www.electriceyerock.com/2025/03/suffocation-glazart-paris-march-7th-2025.html","https://www.electriceyerock.com/2025/01/suffocation-returns-to-paris-in-march.html","https://www.electriceyerock.com/2024/06/suffocation-la-gaite-lyrique-paris-june.html","https://www.electriceyerock.com/2024/06/an-interview-with-suffocation.html","https://www.electriceyerock.com/2024/01/suffocation-petit-bain-paris-january.html","https://www.electriceyerock.com/2022/08/suffocation-backstage-by-mill-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sugar","slug":"sugar","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1341413658388034014","6465381608625299887"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1341413658388034014"],"articleUrls":["https://www.electriceyerock.com/2026/06/sugar-elysee-montmartre-paris-june-13th.html","https://www.electriceyerock.com/2026/01/bob-mould-and-sugar-expand-reunion-tour.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Suicidal Angels","slug":"suicidal-angels","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1906697199949705462","4897045809107723542"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1906697199949705462"],"articleUrls":["https://www.electriceyerock.com/2025/12/suicidal-angels-la-machine-du-moulin.html","https://www.electriceyerock.com/2025/08/morbidfest-2025-brings-extreme-metal.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sunflower Bean","slug":"sunflower-bean","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5221759904557253190","96908962661245396"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["96908962661245396"],"articleUrls":["https://www.electriceyerock.com/2025/04/album-review-sunflower-bean-mortal.html","https://www.electriceyerock.com/2025/02/sunflower-bean-le-zenith-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sungazer","slug":"sungazer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3808883342449994448"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3808883342449994448"],"articleUrls":["https://www.electriceyerock.com/2026/05/sungazer-le-trianon-paris-may-19th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sunn O)))","slug":"sunn-o","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["7534436520114419088","6998322534042490195","1515779563452975004"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6998322534042490195"],"articleUrls":["https://www.electriceyerock.com/2026/02/sunn-o-releases-new-track.html","https://www.electriceyerock.com/2024/04/sunn-o-elysee-montmartre-paris-april.html","https://www.electriceyerock.com/2019/05/sunn-o-has-always-tried-limits-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Supergrass","slug":"supergrass","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5170863794660222473"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5170863794660222473"],"articleUrls":["https://www.electriceyerock.com/2020/02/supergrass-casino-de-paris-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Surf Gang (DJ Set)","slug":"surf-gang-dj-set","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6518961862459027612"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6518961862459027612"],"articleUrls":["https://www.electriceyerock.com/2026/09/surf-gang-dj-set-elysee-montmartre.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Swim School","slug":"swim-school","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8706946527603877703"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8706946527603877703"],"articleUrls":["https://www.electriceyerock.com/2026/03/swim-school-olympia-paris-march-16th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Sylvaine","slug":"sylvaine","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":6,"articleIds":["6215417841055031184","2733971865712198569","6433712633918924101","3054404812360724483","7243743152530732953","5183160429486920935"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2733971865712198569","3054404812360724483","5183160429486920935"],"articleUrls":["https://www.electriceyerock.com/2025/10/sylvaine-conversation-with-kathrine.html","https://www.electriceyerock.com/2025/10/sylvaine-le-forum-vaureal-october-3rd.html","https://www.electriceyerock.com/2025/06/sylvaine-returns-to-paris-area-in.html","https://www.electriceyerock.com/2025/05/sylvaine-les-etoiles-paris-may-29th-2025.html","https://www.electriceyerock.com/2025/05/sylvaine-to-play-solo-show-in-paris.html","https://www.electriceyerock.com/2022/02/our-first-gig-of-2022.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Symphony X","slug":"symphony-x","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2436357801122185416"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2436357801122185416"],"articleUrls":["https://www.electriceyerock.com/2024/09/symphony-x-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"T Bone Burnett","slug":"t-bone-burnett","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5704849304192694541"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/04/album-review-t-bone-burnett-jay.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Taipei Houston","slug":"taipei-houston","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8353327748833197178","7208599603401364277"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8353327748833197178","7208599603401364277"],"articleUrls":["https://www.electriceyerock.com/2023/06/taipei-houston-trabendo-paris-june-8th.html","https://www.electriceyerock.com/2023/04/taipei-houston-trabendo-paris-april.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Taj Mahal / Keb' Mo'","slug":"taj-mahal-keb-mo","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7694146401260249927"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/05/album-review-taj-mahal-keb-mo-room-on.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tarja Turunen","slug":"tarja-turunen","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8614416253253173993"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8614416253253173993"],"articleUrls":["https://www.electriceyerock.com/2023/02/tarja-turunen-la-cigale-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tatouage","slug":"tatouage","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["1873072782694013076","497807291216761012","8072057726927151075","4721961661219449034"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/01/mondial-du-tatouage-grande-halle-de-la.html","https://www.electriceyerock.com/2026/01/the-paris-tattoo-planetarium-will-hold.html","https://www.electriceyerock.com/2025/02/mondial-du-tatouage-grande-halle-de-la.html","https://www.electriceyerock.com/2024/06/an-interview-with-suffocation.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Teddy Swims","slug":"teddy-swims","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["4202752226140505228","5968962804904948573","3386356795327145709","2119804581019565450"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4202752226140505228","2119804581019565450"],"articleUrls":["https://www.electriceyerock.com/2025/02/teddy-swims-le-zenith-paris-february.html","https://www.electriceyerock.com/2025/01/album-review-teddy-swims-ive-tried.html","https://www.electriceyerock.com/2025/01/teddy-swims-to-release-ive-tried.html","https://www.electriceyerock.com/2024/11/teddy-swims-salle-pleyel-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tedeschi Trucks Band","slug":"tedeschi-trucks-band","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":6,"articleIds":["6685372077905901333","2471069285749120360","8755579825414555311","8876658492775263539","3475658369409330452","6054245387503935230"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8755579825414555311"],"articleUrls":["https://www.electriceyerock.com/2026/09/eric-claptons-crossroads-guitar.html","https://www.electriceyerock.com/2026/01/tedeschi-trucks-band-announce-new-album.html","https://www.electriceyerock.com/2022/11/tedeschitrucks-band-bataclan-paris.html","https://www.electriceyerock.com/2019/04/the-tedeschitrucks-band-olympia-paris.html","https://www.electriceyerock.com/2019/02/album-review-tedeschi-trucks-band-signs.html","https://www.electriceyerock.com/2014/04/the-tedeschitrucks-band-olympia-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tenacious D","slug":"tenacious-d","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3877864030485558671","6133750213327561533"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6133750213327561533"],"articleUrls":["https://www.electriceyerock.com/2023/10/tenacious-d-is-coming-back-to-europe.html","https://www.electriceyerock.com/2020/02/tenacious-d-zenith-paris-february-26th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tentative","slug":"tentative","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["980926108585054929"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["980926108585054929"],"articleUrls":["https://www.electriceyerock.com/2025/11/tentative-accor-arena-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Terrorizer","slug":"terrorizer","aliases":[],"alternateSpellings":[],"members":["David Vincent"],"formerMembers":[],"associatedActs":["David Vincent"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":3,"articleIds":["2259634672137121543","6171744279621653866","4897045809107723542"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2259634672137121543"],"articleUrls":["https://www.electriceyerock.com/2025/12/terrorizer-la-machine-du-moulin-rouge.html","https://www.electriceyerock.com/2025/11/an-interview-with-david-vincent-of.html","https://www.electriceyerock.com/2025/08/morbidfest-2025-brings-extreme-metal.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tesla","slug":"tesla","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8495010016527463374"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-tesla-shock.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tesseract","slug":"tesseract","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3561518864365135887"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3561518864365135887"],"articleUrls":["https://www.electriceyerock.com/2026/06/tesseract-hellfest-clisson-june-19th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The 69 Eyes","slug":"the-69-eyes","aliases":["69 Eyes"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["4316096566766402687","6394739955945457237","294511058484276747"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6394739955945457237"],"articleUrls":["https://www.electriceyerock.com/2026/09/the-69-eyes-give-brandon-lee-acoustic.html","https://www.electriceyerock.com/2026/01/the-69-eyes-le-forum-vaureal-january.html","https://www.electriceyerock.com/2025/08/d-d-to-return-to-paris-area-in-new-year.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Altons","slug":"the-altons","aliases":["Altons"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8865038531674252208"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/02/album-review-altons-heartache-in-room-14.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Answer","slug":"the-answer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7809556906697230119"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7809556906697230119"],"articleUrls":["https://www.electriceyerock.com/2016/12/the-answer-le-trabendo-paris-december.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Aristocrats","slug":"the-aristocrats","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2204308076465679238"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2204308076465679238"],"articleUrls":["https://www.electriceyerock.com/2026/06/the-aristocrats-la-cigale-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Black Crowes","slug":"the-black-crowes","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6823056972002277299","2702471101531903336"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2702471101531903336"],"articleUrls":["https://www.electriceyerock.com/2026/03/album-review-black-crowes-pound-of.html","https://www.electriceyerock.com/2022/10/the-black-crowes-olympia-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Black Lips","slug":"the-black-lips","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["3729523409213631132","1764352813481709752","5429914945786708405"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5429914945786708405"],"articleUrls":["https://www.electriceyerock.com/2025/06/the-black-lips-will-release-their-new.html","https://www.electriceyerock.com/2025/03/listen-to-new-black-lips-single-here.html","https://www.electriceyerock.com/2021/12/the-black-lips-trabendo-paris-december.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Blackbyrds","slug":"the-blackbyrds","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8660127677325078247"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8660127677325078247"],"articleUrls":["https://www.electriceyerock.com/2026/07/the-blackbyrds-new-morning-paris-july.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Bros. Landreth","slug":"the-bros-landreth","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["517748591183420375"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["517748591183420375"],"articleUrls":["https://www.electriceyerock.com/2026/02/the-bros-landreth-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Claypool/Lennon Delirium","slug":"the-claypool-lennon-delirium","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7390732804381055823"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/02/album-review-claypoollennon-delirium.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Cockroaches","slug":"the-cockroaches","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2666661690857094083"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/04/the-cockroaches-release-new-track-rough.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Commoners","slug":"the-commoners","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6124699235728585725"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6124699235728585725"],"articleUrls":["https://www.electriceyerock.com/2024/11/the-commoners-badaboum-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Crimson ProjeKct","slug":"the-crimson-projekct","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4822065064987851525"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4822065064987851525"],"articleUrls":["https://www.electriceyerock.com/2014/03/crimson-projekct-trabendo-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Cult","slug":"the-cult","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5419945975003712174"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5419945975003712174"],"articleUrls":["https://www.electriceyerock.com/2016/08/the-cult-qualcomm-stadium-san-diego.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Cure","slug":"the-cure","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["767292237971023065","6106580409643228693","4007238671433430963","4147626765116290163"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4147626765116290163"],"articleUrls":["https://www.electriceyerock.com/2026/08/watch-cures-rock-en-seine-headlining.html","https://www.electriceyerock.com/2026/04/rock-en-seines-full-line-up-revealed.html","https://www.electriceyerock.com/2022/12/fridays-playlist-concerts-of-2022.html","https://www.electriceyerock.com/2022/11/the-cure-accor-arena-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Damned","slug":"the-damned","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["952266493007969607","3319750432760755622","8603912031917985328","8004641375720694456"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["952266493007969607","8603912031917985328","8004641375720694456"],"articleUrls":["https://www.electriceyerock.com/2026/02/the-damned-bataclan-paris-february-1st.html","https://www.electriceyerock.com/2025/11/the-danes-to-smash-it-up-in-paris-in.html","https://www.electriceyerock.com/2024/12/the-damned-elysee-montmartre-paris.html","https://www.electriceyerock.com/2023/03/the-damned-cabaret-sauvage-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Darkness","slug":"the-darkness","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7269864230478358237"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7269864230478358237"],"articleUrls":["https://www.electriceyerock.com/2020/01/the-darkness-la-cigale-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Darts","slug":"the-darts","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2142834135613944877"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2142834135613944877"],"articleUrls":["https://www.electriceyerock.com/2025/07/the-darts-la-mecanique-ondulatoire.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Datsuns","slug":"the-datsuns","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4925736368000643898","4428168779810900438"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4925736368000643898"],"articleUrls":["https://www.electriceyerock.com/2026/07/the-datsuns-la-maroquinerie-paris-july.html","https://www.electriceyerock.com/2026/06/the-datsuns-return-to-paris-in-july.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Dead Daisies","slug":"the-dead-daisies","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2862412786284014884","9078177976415785759"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2862412786284014884","9078177976415785759"],"articleUrls":["https://www.electriceyerock.com/2024/11/the-dead-daisies-elysee-montmartre.html","https://www.electriceyerock.com/2016/12/the-dead-daisies-trabendo-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Dip","slug":"the-dip","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3041545264433965704"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3041545264433965704"],"articleUrls":["https://www.electriceyerock.com/2026/06/the-dip-la-bellevilloise-paris-june-5th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Divine Comedy","slug":"the-divine-comedy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8043852669438250172"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/05/neil-hannon-is-bringing-divine-comedy.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Dresden Dolls","slug":"the-dresden-dolls","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5595601640915382763"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5595601640915382763"],"articleUrls":["https://www.electriceyerock.com/2026/09/the-dresden-dolls-elysee-montmartre.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The DSM IV","slug":"the-dsm-iv","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8822634048387386910"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8822634048387386910"],"articleUrls":["https://www.electriceyerock.com/2025/06/the-dsm-iv-les-etoiles-paris-june-17th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The E Street Band","slug":"the-e-street-band","aliases":["E Street Band","E-Street Band","The E-Street Band"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Bruce Springsteen"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":["Heartland Rock","Rock"],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship","Reviewed Electric Eye artist identity/genre"],"articleCount":2,"articleIds":["8744441217617196842","8672705244779602880"],"reviewedArticleIds":["8744441217617196842"],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/05/bruce-springsteen-and-e-street-band-la.html","https://www.electriceyerock.com/2012/07/bruce-springsteen-e-street-band.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Exploited","slug":"the-exploited","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7981969817769719044"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7981969817769719044"],"articleUrls":["https://www.electriceyerock.com/2023/10/the-exploited-bataclan-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Fleshtones","slug":"the-fleshtones","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8934278562251276039"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8934278562251276039"],"articleUrls":["https://www.electriceyerock.com/2014/12/the-fleshtones-divan-du-monde-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Flower Kings","slug":"the-flower-kings","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6725275822246093280","678497388417762243"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["678497388417762243"],"articleUrls":["https://www.electriceyerock.com/2026/08/the-flower-kings-announce-new-album.html","https://www.electriceyerock.com/2025/06/the-flower-kings-le-trianon-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Funeral Portrait","slug":"the-funeral-portrait","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6277517991509917026"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6277517991509917026"],"articleUrls":["https://www.electriceyerock.com/2025/11/the-funeral-portrait-la-cigale-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Gentle Storm","slug":"the-gentle-storm","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7603058730809808427"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7603058730809808427"],"articleUrls":["https://www.electriceyerock.com/2015/04/the-gentle-storl-divan-du-monde-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Halo Effect","slug":"the-halo-effect","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3137785946318253437","1829021204470073929"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1829021204470073929"],"articleUrls":["https://www.electriceyerock.com/2025/07/heaven-shall-burn-halo-effect-black.html","https://www.electriceyerock.com/2025/01/the-halo-effect-bataclan-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Herons","slug":"the-herons","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8818751471611966719"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8818751471611966719"],"articleUrls":["https://www.electriceyerock.com/2026/05/the-herons-hasard-ludique-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Hollywood Vampires","slug":"the-hollywood-vampires","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5801624021027322977"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/06/hollywood-vampires-zenith-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Honnet Brothers","slug":"the-honnet-brothers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["901705768580208745"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["901705768580208745"],"articleUrls":["https://www.electriceyerock.com/2026/03/the-honnet-brothers-cafe-de-la-danse.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Horrors","slug":"the-horrors","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4639698446344064171"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4639698446344064171"],"articleUrls":["https://www.electriceyerock.com/2025/09/the-horrors-trabendo-paris-september.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Hot Damn!","slug":"the-hot-damn","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5749448752454885869"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5749448752454885869"],"articleUrls":["https://www.electriceyerock.com/2025/12/the-hot-damn-backstage-by-mill-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Last In Line","slug":"the-last-in-line","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1133751506842444419"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1133751506842444419"],"articleUrls":["https://www.electriceyerock.com/2016/11/the-last-in-line-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Last Internationale","slug":"the-last-internationale","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["913024517693065610","8076487239674029658"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["913024517693065610","8076487239674029658"],"articleUrls":["https://www.electriceyerock.com/2026/08/the-last-internationale-adidas-arena.html","https://www.electriceyerock.com/2023/04/the-last-internationale-trabendo-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Lemonheads","slug":"the-lemonheads","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6325919426915859302"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6325919426915859302"],"articleUrls":["https://www.electriceyerock.com/2025/09/the-lemonheads-cafe-de-la-danse-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Libertines","slug":"the-libertines","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1140299269744505168"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1140299269744505168"],"articleUrls":["https://www.electriceyerock.com/2014/08/libertines-zenith-paris-september-30.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Lowland Brothers","slug":"the-lowland-brothers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3369664577012776949"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3369664577012776949"],"articleUrls":["https://www.electriceyerock.com/2026/04/the-lowland-brothers-le-trianon-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Lumineers","slug":"the-lumineers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1052263388570635133"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1052263388570635133"],"articleUrls":["https://www.electriceyerock.com/2025/05/the-lumineers-adidas-arena-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Mastersons","slug":"the-mastersons","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3263712740305653999"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3263712740305653999"],"articleUrls":["https://www.electriceyerock.com/2018/07/the-mastersons-trabendo-paris-july-2nd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Melvins","slug":"the-melvins","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1237771212742348520"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1237771212742348520"],"articleUrls":["https://www.electriceyerock.com/2023/06/the-melvins-trabendo-paris-june-8th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Mentors","slug":"the-mentors","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5069427939937286326"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5069427939937286326"],"articleUrls":["https://www.electriceyerock.com/2023/12/the-mentors-le-klub-paris-december-12th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Mission","slug":"the-mission","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3838804548375541933"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3838804548375541933"],"articleUrls":["https://www.electriceyerock.com/2017/11/the-mission-sse-arena-wembley-london.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Musical Box","slug":"the-musical-box","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Genesis","Steve Hackett"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["640002488673059996"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["640002488673059996"],"articleUrls":["https://www.electriceyerock.com/2025/03/the-musical-box-bataclan-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The National","slug":"the-national","aliases":[],"alternateSpellings":[],"members":["Matt Berninger"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["4823458277577775558"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4823458277577775558"],"articleUrls":["https://www.electriceyerock.com/2024/06/the-national-le-zenith-paris-june-5th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Obsessed","slug":"the-obsessed","aliases":[],"alternateSpellings":[],"members":["Scott \"Wino\" Weinrich"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["1449716375692518163"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/05/doom-metal-legends-obsessed-in-paris-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Pineapple Thief","slug":"the-pineapple-thief","aliases":[],"alternateSpellings":[],"members":["Gavin Harrison"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":3,"articleIds":["6487609883988553341","1742617576512338186","5751257022307079855"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1742617576512338186","5751257022307079855"],"articleUrls":["https://www.electriceyerock.com/2026/09/the-pineapple-thief-far-and-wide-in.html","https://www.electriceyerock.com/2024/02/the-pineapple-thief-elysee-montmartre.html","https://www.electriceyerock.com/2021/10/pineapple-thief-elysee-montmartre-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Pixies","slug":"the-pixies","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7370373257934382715"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7370373257934382715"],"articleUrls":["https://www.electriceyerock.com/2023/03/the-pixies-olympia-paris-march-15th-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Posies","slug":"the-posies","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2390295236461404911","3805993242878470631"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3805993242878470631"],"articleUrls":["https://www.electriceyerock.com/2019/02/5-questions-with-ken-stringfellow-of.html","https://www.electriceyerock.com/2016/04/the-posies-point-ephemere-paris-april_8.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Pretenders","slug":"the-pretenders","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7530079054562238761","3070621368283662940"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3070621368283662940"],"articleUrls":["https://www.electriceyerock.com/2026/09/the-pretenders-story-comes-to-screen-in.html","https://www.electriceyerock.com/2017/06/the-pretenders-salle-pleyel-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Pretty Reckless","slug":"the-pretty-reckless","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5487284523222466559"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5487284523222466559"],"articleUrls":["https://www.electriceyerock.com/2026/06/the-pretty-reckless-hellfest-clisson.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Prodigy","slug":"the-prodigy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2170209734979276702"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2170209734979276702"],"articleUrls":["https://www.electriceyerock.com/2023/12/the-prodigy-olympia-paris-december-10th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Quireboys","slug":"the-quireboys","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["417414423975896245"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/04/album-review-quireboys-amazing-disgrace.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Rasmus","slug":"the-rasmus","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3265604596894226210","9073648904455449282"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3265604596894226210"],"articleUrls":["https://www.electriceyerock.com/2025/11/the-rasmus-la-cigale-paris-november.html","https://www.electriceyerock.com/2025/02/the-rasmus-will-tear-roof-off-la-cigale.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Raven Age","slug":"the-raven-age","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1657785999428087839"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1657785999428087839"],"articleUrls":["https://www.electriceyerock.com/2018/07/the-raven-age-accorhotels-arena-bercy.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Residents","slug":"the-residents","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["509511554275907600","5944770597819557352","6870027453443692247"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6870027453443692247"],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-residents-doctor-dark.html","https://www.electriceyerock.com/2019/02/5-questions-with-bubba-hodges-from.html","https://www.electriceyerock.com/2019/02/the-residents-la-gaite-lyrique-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Rolling Stones","slug":"the-rolling-stones","aliases":[],"alternateSpellings":[],"members":["Ronnie Wood"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":13,"articleIds":["8590369735103407303","4309324364434171160","7558133497062109430","8223495461643906193","5627431620676614447","4971213261583950940","352112205585716231","138781247809978800","461484123954871059","5699155883436583836","7600704829710541376","6738311452493419943","189464433969378974"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4971213261583950940","461484123954871059","5699155883436583836","7600704829710541376","6738311452493419943","189464433969378974"],"articleUrls":["https://www.electriceyerock.com/2026/05/ronnie-wood-at-olympia-with-imelda-may.html","https://www.electriceyerock.com/2026/05/the-rolling-stones-officially-share-new.html","https://www.electriceyerock.com/2025/12/the-rolling-stones-reportedly-scrap.html","https://www.electriceyerock.com/2025/01/these-are-rumored-tour-dates-for.html","https://www.electriceyerock.com/2023/10/listen-to-hackney-diamonds-new-album-by.html","https://www.electriceyerock.com/2022/07/the-rolling-stones-hippodrome-de.html","https://www.electriceyerock.com/2021/08/rhythm-in-peace-charlie-watts.html","https://www.electriceyerock.com/2019/08/fridays-playlist-children-of-stones.html","https://www.electriceyerock.com/2017/10/rolling-stones-u-arena-nanterre-october_25.html","https://www.electriceyerock.com/2017/10/rolling-stones-u-arena-nanterre-october_22.html","https://www.electriceyerock.com/2017/10/rolling-stones-u-arena-nanterre-october.html","https://www.electriceyerock.com/2016/12/rolling-stones-exhibitionism-industrie.html","https://www.electriceyerock.com/2014/06/rolling-stones-stade-de-france-saint.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The SatchVai Band","slug":"the-satchvai-band","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3978641594581631474"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3978641594581631474"],"articleUrls":["https://www.electriceyerock.com/2025/06/the-satchvai-band-palais-des-congres.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Sheepdogs","slug":"the-sheepdogs","aliases":["Sheepdogs"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":7,"articleIds":["8875210586288810942","5098931424072120591","1741500482528981785","396836948261662320","6721524756972944959","7386825068849865225","8684474788530987392"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["396836948261662320","6721524756972944959","7386825068849865225","8684474788530987392"],"articleUrls":["https://www.electriceyerock.com/2026/01/album-review-sheepdogs-keep-out-of-storm.html","https://www.electriceyerock.com/2025/11/the-sheepdogs-return-to-paris-next-year.html","https://www.electriceyerock.com/2024/11/a-conversation-with-ewan-currie-of.html","https://www.electriceyerock.com/2024/11/the-sheepdogs-badaboum-paris-november.html","https://www.electriceyerock.com/2023/10/the-sheepdogs-olympia-paris-october.html","https://www.electriceyerock.com/2022/06/the-sheepdogs-la-maroquinerie-paris.html","https://www.electriceyerock.com/2019/06/the-sheepdogs-point-ephemere-paris-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Sirens","slug":"the-sirens","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["208785750481655776"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["208785750481655776"],"articleUrls":["https://www.electriceyerock.com/2014/12/next-up-sirens-divan-du-monde.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Smashing Pumpkins","slug":"the-smashing-pumpkins","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5983384587635291070"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5983384587635291070"],"articleUrls":["https://www.electriceyerock.com/2024/06/the-smashing-pumpkins-accor-arena-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Soledad Brothers","slug":"the-soledad-brothers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5633078248620373137"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5633078248620373137"],"articleUrls":["https://www.electriceyerock.com/2026/07/the-soledad-brothers-petit-bain-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Sophs","slug":"the-sophs","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2524058292330178407"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2524058292330178407"],"articleUrls":["https://www.electriceyerock.com/2026/05/the-sophs-la-maroquinerie-paris-may-4th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Subways","slug":"the-subways","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["6260710461089796181","9044947215425705366","7310013483654516437"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6260710461089796181","7310013483654516437"],"articleUrls":["https://www.electriceyerock.com/2025/11/the-subways-la-maroquinerie-paris.html","https://www.electriceyerock.com/2025/04/the-subways-to-celebrate-20-years-with.html","https://www.electriceyerock.com/2023/12/the-subways-petit-bain-paris-december.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Tedeschi Trucks Band","slug":"the-tedeschi-trucks-band","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["8755579825414555311","8876658492775263539","3475658369409330452","6054245387503935230"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8876658492775263539","6054245387503935230"],"articleUrls":["https://www.electriceyerock.com/2022/11/tedeschitrucks-band-bataclan-paris.html","https://www.electriceyerock.com/2019/04/the-tedeschitrucks-band-olympia-paris.html","https://www.electriceyerock.com/2019/02/album-review-tedeschi-trucks-band-signs.html","https://www.electriceyerock.com/2014/04/the-tedeschitrucks-band-olympia-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Temperance Movement","slug":"the-temperance-movement","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1022567121227480644","6352371429075692934"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6352371429075692934"],"articleUrls":["https://www.electriceyerock.com/2026/09/the-temperance-movement-make-good-on.html","https://www.electriceyerock.com/2025/03/the-temperance-movement-alhambra-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The The","slug":"the-the","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6296412364866627790"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/the-to-perform-intimate-set-at-bataclan.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Tubes","slug":"the-tubes","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6807292034630273282"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6807292034630273282"],"articleUrls":["https://www.electriceyerock.com/2017/11/the-tubes-sse-arena-wembley-london.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Vaccines","slug":"the-vaccines","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7336315896815173168"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7336315896815173168"],"articleUrls":["https://www.electriceyerock.com/2026/04/the-vaccines-bataclan-paris-april-21st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Vintage Caravan","slug":"the-vintage-caravan","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2163811188679366865"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2163811188679366865"],"articleUrls":["https://www.electriceyerock.com/2025/09/the-vintage-caravan-petit-bain-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Virginmarys","slug":"the-virginmarys","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1756571681555834249"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1756571681555834249"],"articleUrls":["https://www.electriceyerock.com/2025/12/the-virginmarys-backstage-by-mill-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"the Waterboys","slug":"the-waterboys","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8796237749218271191","7601677727177867776"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/04/album-review-waterboys-life-death-and.html","https://www.electriceyerock.com/2019/05/album-review-waterboys-where-action-is.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Weeknd","slug":"the-weeknd","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1350193846040158945"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-weeknd-hurry-up-tomorrow.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Who","slug":"the-who","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["7317617811454782659","4014940056428996040","6778507636949637902","4876874756519699693","5491913680070058092"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4876874756519699693","5491913680070058092"],"articleUrls":["https://www.electriceyerock.com/2026/05/the-who-share-you-better-you-bet-live.html","https://www.electriceyerock.com/2025/05/sigh-zak-is-out-of-who-again.html","https://www.electriceyerock.com/2025/04/the-who-reportedly-sack-zak.html","https://www.electriceyerock.com/2023/06/the-who-la-defense-arena-nanterre-june.html","https://www.electriceyerock.com/2015/06/the-who-le-zenith-paris-june-30-2015.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Wildhearts","slug":"the-wildhearts","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["4676265132935819652","8280876693990233978","3547654057648432326"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8280876693990233978"],"articleUrls":["https://www.electriceyerock.com/2026/03/ginger-wildheart-diagnosed-with-cancer.html","https://www.electriceyerock.com/2019/10/the-wildhearts-o-sullivans-backstage-by.html","https://www.electriceyerock.com/2019/05/album-review-wildhearts-renaissance-men.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"The Winery Dogs","slug":"the-winery-dogs","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6109900464017382529"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6109900464017382529"],"articleUrls":["https://www.electriceyerock.com/2023/10/the-winery-dogs-bataclan-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Therapy?","slug":"therapy","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["2396912765593023630","6566596584849475020","2303056862064571504","5555022776457705772"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2396912765593023630","6566596584849475020","5555022776457705772"],"articleUrls":["https://www.electriceyerock.com/2024/12/therapy-petit-bain-paris-december-10th.html","https://www.electriceyerock.com/2022/05/therapy-la-boule-noire-paris-may-4th.html","https://www.electriceyerock.com/2019/02/andy-cairns-from-therapy-checks-in.html","https://www.electriceyerock.com/2019/02/therapy-la-maroquinerie-paris-february.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Therion","slug":"therion","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8725672993146284878"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8725672993146284878"],"articleUrls":["https://www.electriceyerock.com/2024/02/therion-la-machine-paris-february-25th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"These New Puritans","slug":"these-new-puritans","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["871134586309669385"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-these-new-puritans-inside.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Thirty Seconds To Mars","slug":"thirty-seconds-to-mars","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4077739879641511258"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4077739879641511258"],"articleUrls":["https://www.electriceyerock.com/2024/05/thirty-seconds-to-mars-accor-arena.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Thomas Guerlet","slug":"thomas-guerlet","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2878213792068069832"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2878213792068069832"],"articleUrls":["https://www.electriceyerock.com/2022/03/thomas-guerlet-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tift Merritt","slug":"tift-merritt","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5514035593089756112"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5514035593089756112"],"articleUrls":["https://www.electriceyerock.com/2017/11/tift-merritt-cafe-de-la-danse-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tiwayo","slug":"tiwayo","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7382771587095643143"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7382771587095643143"],"articleUrls":["https://www.electriceyerock.com/2026/06/tiwayo-la-bellevilloise-paris-june-5th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Todd Rundgren","slug":"todd-rundgren","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4747875135199890472"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/06/todd-rundgren-finally-returns-to-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tokyo Blade","slug":"tokyo-blade","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6409269926824189105"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/01/album-review-tokyo-blade-time-is-fire.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tom Morello","slug":"tom-morello","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5345421111066808879","7256174837246364853"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7256174837246364853"],"articleUrls":["https://www.electriceyerock.com/2025/02/black-sabbath-reunites-again.html","https://www.electriceyerock.com/2024/06/tom-morello-accor-arena-paris-june-16th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tommy Emmanuel","slug":"tommy-emmanuel","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3101121915876826359"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3101121915876826359"],"articleUrls":["https://www.electriceyerock.com/2024/01/tommy-emmanuel-olympia-paris-january.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tommy Henriksen","slug":"tommy-henriksen","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["Hollywood Vampires","Alice Cooper","Alice Cooper Band"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":3,"articleIds":["5281502065722606855","7625644598739536459","2669427691178328163"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/09/crossbone-skully-are-condemned-to-rock.html","https://www.electriceyerock.com/2026/09/hollywood-vampires-doc-to-premiere-next.html","https://www.electriceyerock.com/2017/12/the-alice-cooper-band-pre-show-party-la.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tony Iommi","slug":"tony-iommi","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1498468518662435532","5345421111066808879"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/07/tony-iommi-announces-new-album-listen.html","https://www.electriceyerock.com/2025/02/black-sabbath-reunites-again.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Toots \u0026 the Maytals","slug":"toots-the-maytals","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["2712619244980338729","5222027499920851328"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2020/09/rip-frederick-nathaniel-toots-hibbert.html","https://www.electriceyerock.com/2018/10/toots-maytals-lolympia-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tori Amos","slug":"tori-amos","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3753362637579049533"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3753362637579049533"],"articleUrls":["https://www.electriceyerock.com/2026/04/tori-amos-olympia-paris-april-28th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Toto","slug":"toto","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["4792317011323756214","5515148429134391015","3304797490155395438"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3304797490155395438"],"articleUrls":["https://www.electriceyerock.com/2025/01/toto-to-return-to-paris-with.html","https://www.electriceyerock.com/2023/11/toto-to-play-paris-next-summer.html","https://www.electriceyerock.com/2015/05/toto-le-zenith-paris-may-27-2015.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tower of Power","slug":"tower-of-power","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["135877799508894438"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["135877799508894438"],"articleUrls":["https://www.electriceyerock.com/2019/05/tower-of-power-la-cigale-paris-may-21st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Transatlantic","slug":"transatlantic","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5348409370546222016"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5348409370546222016"],"articleUrls":["https://www.electriceyerock.com/2022/07/transatlantic-lolympia-paris-july-28th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tremonti","slug":"tremonti","aliases":[],"alternateSpellings":[],"members":["Mark Tremonti"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":2,"articleIds":["3977462189974100497","7945373347917762117"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3977462189974100497"],"articleUrls":["https://www.electriceyerock.com/2025/02/tremonti-alhambra-paris-february-16th.html","https://www.electriceyerock.com/2025/01/album-review-tremonti-end-will-show-us.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Trivax","slug":"trivax","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["8059962880210138618","1163451702371373593"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8059962880210138618"],"articleUrls":["https://www.electriceyerock.com/2025/12/trivax-backstage-by-mill-paris-december.html","https://www.electriceyerock.com/2025/09/absu-on-tour-to-celebrate-30-years-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Trivium","slug":"trivium","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["7936257074836491714","4155133538388144257","3722575939697885601"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3722575939697885601"],"articleUrls":["https://www.electriceyerock.com/2026/08/in-flames-trivium-join-forces-for.html","https://www.electriceyerock.com/2025/01/bullet-for-my-valentine-and-trivium-to.html","https://www.electriceyerock.com/2023/02/trivium-olympia-paris-february-1st-2023.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Trixie Whitley","slug":"trixie-whitley","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7949244520803817669"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/04/album-review-trixie-whitley-lacuna.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Trust","slug":"trust","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5812296869669900489","3313804065219623977"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5812296869669900489","3313804065219623977"],"articleUrls":["https://www.electriceyerock.com/2022/10/trust-olympia-paris-october-19th-2022.html","https://www.electriceyerock.com/2017/11/trust-elysee-montmartre-paris-november.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Ty Segall \u0026 Freedom Band","slug":"ty-segall-freedom-band","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8665536615605938893"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-ty-segall-freedom-band.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Tyler Bryant \u0026 the Shakedown","slug":"tyler-bryant-the-shakedown","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3878999508751011115"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2017/07/tyler-bryant-shakedown-stade-de-france.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"U2","slug":"u2","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7579014282487467525"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7579014282487467525"],"articleUrls":["https://www.electriceyerock.com/2017/07/u2-stade-de-france-st-denis-july-26th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Uncle Acid and the Deadbeats","slug":"uncle-acid-and-the-deadbeats","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["4243243810146613459","95078631046937549"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/06/uncle-acid-and-deadbeats-hellfest.html","https://www.electriceyerock.com/2025/01/uncle-acid-and-deadbeats-alhambra-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Unsane","slug":"unsane","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3706131440547074854"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3706131440547074854"],"articleUrls":["https://www.electriceyerock.com/2026/04/unsane-petit-bain-paris-april-4th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Uriah Heep","slug":"uriah-heep","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["955945727115433257","4871614088574468308","6179733245503248515","1429636807267963176"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6179733245503248515","1429636807267963176"],"articleUrls":["https://www.electriceyerock.com/2026/08/ex-acdc-drummer-chris-slade-retires.html","https://www.electriceyerock.com/2026/04/uriah-heep-returns-to-paris-in-fall.html","https://www.electriceyerock.com/2022/10/uriah-heep-olympia-paris-october-16th.html","https://www.electriceyerock.com/2019/01/uriah-heep-la-cigale-paris-january-22nd.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Varukers","slug":"varukers","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5310330220034938391"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5310330220034938391"],"articleUrls":["https://www.electriceyerock.com/2026/01/varukers-tattoo-planetarium-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Veronica Swift","slug":"veronica-swift","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1586784386998165280"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1586784386998165280"],"articleUrls":["https://www.electriceyerock.com/2026/07/veronica-swift-new-morning-paris-july.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Verset Zero","slug":"verset-zero","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5143530449104226490"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5143530449104226490"],"articleUrls":["https://www.electriceyerock.com/2025/11/verset-zero-mains-doeuvres-saint-ouen.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Vintage Trouble","slug":"vintage-trouble","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4443742465215946180"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4443742465215946180"],"articleUrls":["https://www.electriceyerock.com/2015/05/vintage-trouble-stade-de-france-st.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Violet Grohl","slug":"violet-grohl","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5135990311762691472"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5135990311762691472"],"articleUrls":["https://www.electriceyerock.com/2026/09/violet-grohl-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Vltimas","slug":"vltimas","aliases":["VLTIMAS"],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":["David Vincent"],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["6171744279621653866"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2025/11/an-interview-with-david-vincent-of.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Vomitory","slug":"vomitory","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1296251141646051149","5084575298048159186"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1296251141646051149"],"articleUrls":["https://www.electriceyerock.com/2026/04/vomitory-la-machine-du-moulin-rouge.html","https://www.electriceyerock.com/2025/10/hypocrisy-abbath-vomitory-and-vreid.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Vreid","slug":"vreid","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5772764772597382964","5084575298048159186"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5772764772597382964"],"articleUrls":["https://www.electriceyerock.com/2026/04/vreid-la-machine-du-moulin-rouge-paris.html","https://www.electriceyerock.com/2025/10/hypocrisy-abbath-vomitory-and-vreid.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"W.A.F.P.","slug":"w-a-f-p","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["2984808427202524265"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["2984808427202524265"],"articleUrls":["https://www.electriceyerock.com/2025/03/wafp-quartier-general-oberkampf-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"W.A.S.P.","slug":"w-a-s-p","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["3469800381023921396","7926973378583288561"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3469800381023921396","7926973378583288561"],"articleUrls":["https://www.electriceyerock.com/2025/06/wasp-le-forum-vaureal-june-10th-2025.html","https://www.electriceyerock.com/2017/10/wasp-elysee-montmartre-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Walter Trout","slug":"walter-trout","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":5,"articleIds":["2058254558546220743","4436509390834159803","4682825929832214059","6525015088382394746","6688035926209359646"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4436509390834159803","4682825929832214059","6525015088382394746"],"articleUrls":["https://www.electriceyerock.com/2026/09/walter-trout-sounds-sign-of-times-in.html","https://www.electriceyerock.com/2024/04/walter-trout-alhambra-paris-april-30th.html","https://www.electriceyerock.com/2023/06/walter-trout-cafe-de-la-danse-paris.html","https://www.electriceyerock.com/2019/05/walter-trout-la-cigale-paris-may-26th.html","https://www.electriceyerock.com/2019/02/album-review-walter-trout-survivor-blues.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Warbringer","slug":"warbringer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8947770292664048526"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8947770292664048526"],"articleUrls":["https://www.electriceyerock.com/2025/06/warbringer-la-machine-du-moulin-rouge.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Wargasm","slug":"wargasm","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["3212476356200160861","3362193983174062138","2542164659318268165"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3362193983174062138","2542164659318268165"],"articleUrls":["https://www.electriceyerock.com/2026/09/first-they-told-us-to-spit-now-wargasm.html","https://www.electriceyerock.com/2026/06/wargasm-nouveau-casino-paris-june-7th.html","https://www.electriceyerock.com/2026/01/wargasm-le-zenith-paris-january-18th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Warren Haynes","slug":"warren-haynes","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["9132053675050017991","4403718647023411205"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["9132053675050017991"],"articleUrls":["https://www.electriceyerock.com/2025/07/warren-haynes-la-cigale-paris-july-8th.html","https://www.electriceyerock.com/2025/05/warren-haynes-to-play-solo-show-in.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"We Came As Romans","slug":"we-came-as-romans","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1191393304973412059"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1191393304973412059"],"articleUrls":["https://www.electriceyerock.com/2026/06/we-came-as-romans-hellfest-clisson-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Weezer","slug":"weezer","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["5828897150056424345","8636462224121425009"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/08/weezer-returns-to-paris-in-2027.html","https://www.electriceyerock.com/2019/03/album-review-weezer-weezer-black.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"West Side Story","slug":"west-side-story","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8435051789721387893"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8435051789721387893"],"articleUrls":["https://www.electriceyerock.com/2023/12/west-side-story-theatre-du-chatelet.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Whatmore","slug":"whatmore","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["1722054346673829083","4463408003436594363"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4463408003436594363"],"articleUrls":["https://www.electriceyerock.com/2026/05/whatmore-announces-paris-return.html","https://www.electriceyerock.com/2026/05/whatmore-bataclan-paris-may-13th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Whiplash","slug":"whiplash","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1969525538088714658"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1969525538088714658"],"articleUrls":["https://www.electriceyerock.com/2026/01/whiplash-tattoo-planetarium-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Whitechapel","slug":"whitechapel","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["8892613140435302132","9096230453741630867","568450624034831926"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8892613140435302132"],"articleUrls":["https://www.electriceyerock.com/2026/02/whitechapel-le-zenith-paris-february.html","https://www.electriceyerock.com/2025/11/lorna-shore-headlining-ultimate.html","https://www.electriceyerock.com/2025/05/whitechapel-and-northland-to-co.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Whitesnake","slug":"whitesnake","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["7222916313010048448","3650360871563364505","6723108011197804601"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6723108011197804601"],"articleUrls":["https://www.electriceyerock.com/2020/08/fridays-mondays-playlist-mixing-desk.html","https://www.electriceyerock.com/2019/05/album-review-whitesnake-flesh-blood.html","https://www.electriceyerock.com/2016/07/whitesnake-olympia-paris-july-19th-2016.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Wilco","slug":"wilco","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":4,"articleIds":["6106580409643228693","7327006856375945885","7407471343929664398","1199240275850032097"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7407471343929664398","1199240275850032097"],"articleUrls":["https://www.electriceyerock.com/2026/04/rock-en-seines-full-line-up-revealed.html","https://www.electriceyerock.com/2025/07/jeff-tweedy-brings-new-triple-album.html","https://www.electriceyerock.com/2019/09/wilco-le-trianon-paris-september-22nd.html","https://www.electriceyerock.com/2016/11/wilco-casino-de-paris-paris-well-duh.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Winery Dogs","slug":"winery-dogs","aliases":[],"alternateSpellings":[],"members":["Richie Kotzen"],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":["Reviewed Electric Eye artist relationship"],"articleCount":1,"articleIds":["6109900464017382529"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2023/10/the-winery-dogs-bataclan-paris-october.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Winter","slug":"winter","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8588533215645410829"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8588533215645410829"],"articleUrls":["https://www.electriceyerock.com/2024/02/winter-trabendo-paris-february-24th-2024.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Wisdom In Chains","slug":"wisdom-in-chains","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["4902827288473666526"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["4902827288473666526"],"articleUrls":["https://www.electriceyerock.com/2026/02/wisdom-in-chains-le-forum-vaureal.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Wishbone Ash","slug":"wishbone-ash","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["7336096841359565282","6211402681344897177"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["6211402681344897177"],"articleUrls":["https://www.electriceyerock.com/2025/01/wishbone-ash-cancels-tour-dates-as-andy.html","https://www.electriceyerock.com/2014/04/wishbone-ash-divan-du-monde-paris-april.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Witch Club Satan","slug":"witch-club-satan","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8311910162617965400"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["8311910162617965400"],"articleUrls":["https://www.electriceyerock.com/2026/03/witch-club-satan-le-zenith-paris-march.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Witch Post","slug":"witch-post","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["157172446105997324"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["157172446105997324"],"articleUrls":["https://www.electriceyerock.com/2026/05/witch-post-hasard-ludique-paris-may.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Written By Wolves","slug":"written-by-wolves","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["5155238821122138644"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["5155238821122138644"],"articleUrls":["https://www.electriceyerock.com/2026/05/written-by-wolves-la-maroquinerie-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Wu-Tang Clan","slug":"wu-tang-clan","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["1483096049335788607","3075953455690355891","6920285089983876321"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1483096049335788607","6920285089983876321"],"articleUrls":["https://www.electriceyerock.com/2026/03/wu-tang-clan-accor-arena-paris-march.html","https://www.electriceyerock.com/2025/10/wu-tang-clan-to-play-paris-on-their.html","https://www.electriceyerock.com/2019/05/wu-tang-clan-accorhotels-arena-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Wynchester","slug":"wynchester","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["3977813432769374209"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["3977813432769374209"],"articleUrls":["https://www.electriceyerock.com/2020/02/winchester-zenith-paris-february-26th.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Yes","slug":"yes","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":3,"articleIds":["602191231262732942","1587432380776789311","37726129496199704"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1587432380776789311"],"articleUrls":["https://www.electriceyerock.com/2026/01/yes-returns-to-paris-to-play-fragile-in.html","https://www.electriceyerock.com/2024/05/yes-salle-pleyel-paris-may-20th-2024.html","https://www.electriceyerock.com/2024/05/roger-dean-artwork-of-yes-salle-pleyel.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Yngwie Malmsteen","slug":"yngwie-malmsteen","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8321185556870236789"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-yngwie-malmsteen-blue.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Yü","slug":"yu","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["1541612420026768427"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["1541612420026768427"],"articleUrls":["https://www.electriceyerock.com/2026/03/yu-bataclan-paris-march-20th-2026.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Zakk Wylde","slug":"zakk-wylde","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["9139629339075941914"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/01/zakk-wylde-brings-black-label-society.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Zeal and Ardor","slug":"zeal-and-ardor","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["8785593433083274146"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2018/12/zeal-and-ardour-la-cigale-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Zeal \u0026 Ardor","slug":"zeal-ardor","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["6237841168689306416"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2019/03/album-review-zeal-ardor-live-in-london.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"Zia Victoria","slug":"zia-victoria","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":1,"articleIds":["7228409406927010441"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":["7228409406927010441"],"articleUrls":["https://www.electriceyerock.com/2023/09/zia-victoria-salle-pleyel-paris.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null},{"schemaVersion":1,"canonicalName":"ZZ Top","slug":"zz-top","aliases":[],"alternateSpellings":[],"members":[],"formerMembers":[],"associatedActs":[],"sideProjects":[],"collaborators":[],"producers":[],"songwriters":[],"genres":[],"keywords":[],"musicBrainzId":null,"appleArtistId":null,"appleIdentityConfidence":null,"ambiguityClass":"distinctive","identityEvidence":[],"articleCount":2,"articleIds":["6325116386435382454","5768453776545043092"],"reviewedArticleIds":[],"concertReviewArchiveArticleIds":[],"articleUrls":["https://www.electriceyerock.com/2026/08/rip-frank-beard.html","https://www.electriceyerock.com/2019/06/zz-top-la-seine-musicale-boulogne-june.html"],"lastIdentityUpdatedAt":null,"lastAppleCatalogueUpdatedAt":null}],"articleOverrides":{"5991223662652039773":{"excludedArtists":["Marvel","Black Sabbath","Manowar","Ozzy Osbourne"],"identityEvidence":["Reviewed themed-playlist identity: Marvel is an editorial theme, not an artist subject","The article expressly excludes Black Sabbath's Iron Man and Manowar's Thor from the playlist concept; Ozzy Osbourne is not an article subject"],"recommendationTheme":{"label":"Marvel superheroes","mode":"THEME_PRIMARY","watchQueries":["Avengers","Iron Man","Black Panther"],"maxWatchItems":6,"watchItems":[{"title":"Avengers","year":2012,"url":"https://tv.apple.com/fr/movie/avengers/umc.cmc.7i757ymuvffa02onn3uva0emx"},{"title":"Iron Man","year":2008,"url":"https://tv.apple.com/fr/movie/iron-man/umc.cmc.219lnb4s678o8roez3o905h7r"},{"title":"Black Panther","year":2018,"url":"https://tv.apple.com/fr/movie/black-panther/umc.cmc.53u1tdqk891nlpuvdh8ne00pb"}]}},"3124541008960499514":{"primaryArtists":["Floor Jansen"],"identityEvidence":["Reviewed exact Blogger post identity"]},"4579274501673632187":{"primaryArtists":["Dolly Parton"],"identityEvidence":["Reviewed editorial-subject identity"]},"8744441217617196842":{"primaryArtists":["Bruce Springsteen","The E Street Band"],"identityEvidence":["Reviewed combined-billing article identity"]}}});


function eeArtistRegistry_() {
  return EE_APPLE_ARTIST_REGISTRY;
}

function eeExactEntityInText_(text,name) {return eeContains_(text,name);}

function eeTitleArtistCandidate_(title) {
  title=String(title||"");
  var concert=title.match(/^(.+?)\s+@\s+/);
  var action=title.match(/^(.+?)\s+(?:announce|announces|release|releases|share|shares|unveil|unveils|return|returns|back|perform|performs|bring|brings|headline|headlines)\b/i);
  var infinitive=title.match(/^(.+?)\s+to\s+(?:celebrate|perform|play|bring|return|release|announce|headline|tour|mark)\b/i);
  var album=title.match(/^album review\s*(?::|[–-])\s*(.+?)(?:\s+[–-]\s+|$)/i);
  var colon=title.match(/^([^:]{1,80})\s*:\s+.+$/);

  return String((concert||action||infinitive||album||colon||[])[1]||"").trim();
}

function eeIdentityNonArtist_(value,structuralLabels) {
  var normalized=eeNorm_(value);
  if(!normalized)return true;
  if(structuralLabels&&structuralLabels[normalized])return true;
  return /^(?:news|review|music|concert|concert review|festival|tour|tour dates|video|album|album review|single|song|track|show|tickets?|playlist|friday'?s playlist|interview|obituary|opening act|opener|photo(?:graphy|s)?|pictures?|paris|new|rock|hard rock|classic rock|alternative rock|indie rock|progressive rock|prog|blues|blues rock|metal|heavy metal|death metal|black metal|thrash metal|doom metal|country|folk|americana|pop|punk|punk rock|hardcore|jazz|electronic|electronica|hip hop|rap|r&b|soul|funk|reggae|ska)$/i.test(normalized);
}

function eeColonTitleArtistValidated_(candidate,structuralLabels) {

  candidate=String(candidate||"").trim();

  var normalized=eeNorm_(candidate);

  if(!normalized||eeIdentityNonArtist_(candidate,structuralLabels))return false;

  var response;

  try{

    response=eeAppleSearch_({

      term:candidate,

      storefront:eeAppleSettings_().storefront,

      media:"music",

      entity:"album"

    });

  }catch(error){

    return false;

  }

  var albumsByArtist={};

  (response.results||[]).forEach(function(raw){

    if(eeNorm_(raw.artistName||"")!==normalized)return;

    var artistId=String(raw.artistId||raw.collectionArtistId||"");

    var collectionId=String(raw.collectionId||"");

    if(!artistId||!collectionId)return;

    if(!albumsByArtist[artistId])albumsByArtist[artistId]={};

    albumsByArtist[artistId][collectionId]=true;

  });

  return Object.keys(albumsByArtist).some(function(artistId){

    return Object.keys(albumsByArtist[artistId]).length>=2;

  });

}

function eeFastArticleIdentity_(post, registry) {
  registry=registry||eeArtistRegistry_();

  var postId=String(post.id||""),
      override=(registry.articleOverrides||{})[postId]||null,
      authoritativeOverride=!!(
        override &&
        (override.primaryArtists||[]).length
      ),
      labels=(post.labels||[]).map(function(value){
        return String(value||"").trim();
      }),
      normalizedLabels={},
      structuralLabels={};

  labels.forEach(function(value){
    normalizedLabels[eeNorm_(value)]=true;
  });

  (registry.structuralLabels||[]).forEach(function(value){
    structuralLabels[eeNorm_(value)]=true;
  });

  var title=String(post.title||""),
      body=String(post.content||"")
        .replace(/<[^>]+>/g," ")
        .replace(/&nbsp;|&#160;/gi," "),
      normalizedBody=eeNorm_(body),
      matches=[],
      playlistArticle=
        /\bplaylist\b/i.test(title) ||
        labels.some(function(value){
          return /\bplaylist\b/i.test(String(value||""));
        });

  function evidenceFor(artist){
    var names=eeUnique_(
      [artist.canonicalName]
        .concat(artist.aliases||[])
        .concat(artist.alternateSpellings||[])
    );

    var structuralArtist=names.some(function(name){
      return eeIdentityNonArtist_(name,structuralLabels);
    });

    var titleCandidate=eeNorm_(eeTitleArtistCandidate_(title));

    var independentStructuralTitle=
      structuralArtist &&
      names.some(function(name){
        return eeNorm_(name)===titleCandidate;
      });

    var exactLabel=names.some(function(name){
      var key=eeNorm_(name);
      return normalizedLabels[key]&&!eeIdentityNonArtist_(key,structuralLabels);
    });

    var titleMatch=names.some(function(name){
      return eeExactEntityInText_(title,name);
    });

    var articleKnown=(artist.articleIds||[])
      .map(String)
      .indexOf(postId)!==-1;

    var reviewedKnown=(artist.reviewedArticleIds||[])
      .map(String)
      .indexOf(postId)!==-1;

    var relationshipTerms=[]
      .concat(
        artist.members||[],
        artist.formerMembers||[],
        artist.associatedActs||[],
        artist.sideProjects||[],
        artist.keywords||[]
      );

    var relationshipHits=relationshipTerms.filter(function(name){
      return eeExactEntityInText_(title+" "+body,name);
    });

    var mentions=names.reduce(function(total,name){
      var needle=eeNorm_(name);
      if(!needle)return total;
      return total+(normalizedBody.split(needle).length-1);
    },0);

    var ambiguous=
      artist.ambiguityClass &&
      artist.ambiguityClass!=="distinctive";

    // A reviewed-article association is direct editorial metadata.
    // General articleIds are advisory only and must never establish identity:
    // those associations can include artists merely connected through related
    // articles, bills, or other shared relationships.
    var accepted=
      reviewedKnown ||
      independentStructuralTitle ||
      (
        !structuralArtist &&
        !ambiguous &&
        (exactLabel||titleMatch)
      ) ||
      (
        !structuralArtist &&
        ambiguous &&
        exactLabel &&
        (relationshipHits.length>0||mentions>=2)
      );

    return {
      accepted:accepted,
      score:
        reviewedKnown?125:
        independentStructuralTitle?115:
        exactLabel&&relationshipHits.length?110:
        exactLabel&&mentions>=2?105:
        exactLabel?96:
        titleMatch?88:
        mentions>=3?92:
        mentions>=2?90:
        0,
      evidence:[
        reviewedKnown&&"reviewed article association",
        independentStructuralTitle&&
          "independent title-derived artist identity",
        exactLabel&&"exact Blogger artist label",
        titleMatch&&"bounded title identity",
        mentions>=2&&
          ("repeated body mentions: "+String(mentions)),
        relationshipHits.length&&
          ("relationship corroboration: "+relationshipHits.join(", "))
      ].filter(Boolean),
      ambiguous:ambiguous
    };
  }

  if(authoritativeOverride){
    (override.primaryArtists||[]).forEach(function(name){
      var artist=(registry.artists||[]).filter(function(value){
        return eeNorm_(value.canonicalName)===eeNorm_(name);
      })[0];

      if(artist){
        matches.push({
          artist:artist,
          score:130,
          evidence:override.identityEvidence||
            ["reviewed article override"],
          ambiguous:false
        });
      }
    });
  }else{
    if(playlistArticle){
      var playlistHits=[];

      (registry.artists||[]).forEach(function(artist){
        var names=eeUnique_(
          [artist.canonicalName]
            .concat(artist.aliases||[])
            .concat(artist.alternateSpellings||[])
        );

        // Generic/reused names still require the normal ambiguity resolver.
        if(
          artist.ambiguityClass &&
          artist.ambiguityClass!=="distinctive"
        )return;

        var firstIndex=-1;

        names.forEach(function(name){
          if(!eeExactEntityInText_(body,name))return;

          var index=normalizedBody.indexOf(eeNorm_(name));
          if(index<0)index=999999999;

          if(firstIndex<0||index<firstIndex){
            firstIndex=index;
          }
        });

        if(firstIndex>=0){
          playlistHits.push({
            artist:artist,
            index:firstIndex
          });
        }
      });

      playlistHits.sort(function(a,b){
        return a.index-b.index ||
          String(a.artist.canonicalName||"").localeCompare(
            String(b.artist.canonicalName||"")
          );
      });

      // Multi-artist payloads are intentional for playlists.
      // Bound fan-out so one huge playlist cannot explode catalogue work.
      playlistHits.slice(0,12).forEach(function(hit){
        matches.push({
          artist:hit.artist,
          score:112,
          evidence:["playlist article-local artist"],
          ambiguous:false
        });
      });
    }else{
      (registry.artists||[]).forEach(function(artist){
        var result=evidenceFor(artist);

        if(result.accepted){
          matches.push({
            artist:artist,
            score:result.score,
            evidence:result.evidence,
            ambiguous:result.ambiguous
          });
        }
      });
    }
  }

  // A clearly named artist must be allowed into discovery even when it is
  // not yet present in the embedded registry. This creates an UNRESOLVED
  // artist candidate instead of immediately falling back to generic Rock.
  //
  // Known ambiguous names (e.g. Wargasm) do NOT use this shortcut.
  if(!authoritativeOverride&&!playlistArticle){
    var unresolvedCandidate=String(
          eeTitleArtistCandidate_(title)||""
        ).trim(),
        normalizedCandidate=eeNorm_(unresolvedCandidate),
        colonPrefix=title.match(/^([^:]{1,80})\s*:\s+/),
        colonDerived=!!colonPrefix&&
          eeNorm_(colonPrefix[1])===normalizedCandidate,
        knownCandidate=(registry.artists||[]).some(function(artist){
          return eeUnique_(
            [artist.canonicalName]
              .concat(artist.aliases||[])
              .concat(artist.alternateSpellings||[])
          ).some(function(name){
            return eeNorm_(name)===normalizedCandidate;
          });
        }),
        knownCompositeCandidate=
          /\s(?:and|&|\+)\s/i.test(unresolvedCandidate) &&
          matches.filter(function(match){
            var artist=(match||{}).artist||{};
            return eeUnique_(
              [artist.canonicalName]
                .concat(artist.aliases||[])
                .concat(artist.alternateSpellings||[])
            ).some(function(name){
              return eeExactEntityInText_(
                unresolvedCandidate,
                name
              );
            });
          }).length>=2;

    if(
      unresolvedCandidate &&
      normalizedCandidate &&
      !knownCandidate &&
      !knownCompositeCandidate &&
      !eeIdentityNonArtist_(unresolvedCandidate,structuralLabels) &&
      (
        !colonDerived ||
        eeColonTitleArtistValidated_(
          unresolvedCandidate,
          structuralLabels
        )
      )
    ){
      var unresolvedKey=normalizedCandidate
        .replace(/[^a-z0-9]+/g,"-")
        .replace(/^-|-$/g,"");

      if(unresolvedKey){
        matches.push({
          artist:{
            canonicalName:unresolvedCandidate,
            slug:unresolvedKey,
            aliases:[],
            alternateSpellings:[],
            ambiguityClass:"distinctive"
          },
          score:114,
          evidence:["unresolved title-derived artist identity"],
          ambiguous:false
        });
      }
    }
  }

  /*
   * Body-only artist discovery is a fallback, not an additional identity
   * source once stronger title/label evidence already exists.
   *
   * Restrict this path to known distinctive registry artists and require a
   * clearly dominant repeated body mention. Reused/generic names such as
   * Earth or Wargasm still require contextual disambiguation.
   */
  // A single exact title-derived artist outranks shared article associations.
  // This prevents openers/bill-mates attached to the same article from
  // becoming primary subjects.
  if(!authoritativeOverride&&!playlistArticle){
    var authoritativeTitle=eeNorm_(eeTitleArtistCandidate_(title));
    if(authoritativeTitle){
      var titleMatches=matches.filter(function(match){
        var artist=match.artist||{};
        return eeUnique_(
          [artist.canonicalName]
            .concat(artist.aliases||[])
            .concat(artist.alternateSpellings||[])
        ).some(function(name){
          return eeNorm_(name)===authoritativeTitle;
        });
      });
      if(titleMatches.length===1)matches=titleMatches;
    }
  }

  if(!matches.length&&!authoritativeOverride){
    var bodyKnown=[],
        boundedBody=" "+normalizedBody+" ";

    (registry.artists||[]).forEach(function(artist){
      if(
        String(artist.ambiguityClass||"")!=="distinctive"
      )return;

      var names=eeUnique_(
        [artist.canonicalName]
          .concat(artist.aliases||[])
          .concat(artist.alternateSpellings||[])
      );

      if(names.some(function(name){return eeIdentityNonArtist_(name,structuralLabels);}))return;

      var mentions=0;

      names.forEach(function(name){
        var needle=eeNorm_(name);
        if(!needle)return;

        var count=boundedBody
          .split(" "+needle+" ")
          .length-1;

        if(count>mentions)mentions=count;
      });

      if(mentions>=2){
        bodyKnown.push({
          artist:artist,
          mentions:mentions
        });
      }
    });

    bodyKnown.sort(function(a,b){
      return b.mentions-a.mentions ||
        String(a.artist.canonicalName||"")
          .localeCompare(
            String(b.artist.canonicalName||"")
          );
    });

    if(bodyKnown.length){
      var topBody=bodyKnown[0],
          secondBody=bodyKnown[1]||null,
          dominantBody=
            !secondBody ||
            topBody.mentions>=secondBody.mentions+2;

      if(dominantBody){
        matches.push({
          artist:topBody.artist,
          score:92,
          evidence:[
            "dominant repeated body identity",
            "repeated body mentions: "+
              String(topBody.mentions)
          ],
          ambiguous:false
        });
      }
    }
  }

  if(!matches.length&&!authoritativeOverride){
    var candidate=eeTitleArtistCandidate_(title),
        candidateNorm=eeNorm_(candidate),
        ambiguousWords={
          beat:true,
          down:true,
          possessed:true,
          live:true,
          ghost:true,
          tool:true,
          kiss:true,
          sparks:true
        },
        corroborated=labels.some(function(label){
          return eeNorm_(label)===candidateNorm;
        });

    if(
      candidate &&
      corroborated &&
      !eeIdentityNonArtist_(candidate,structuralLabels) &&
      !ambiguousWords[candidateNorm]
    ){
      matches.push({
        artist:{
          canonicalName:candidate,
          slug:candidateNorm.replace(/\s+/g,"-"),
          aliases:[],
          articleIds:[],
          ambiguityClass:"provisional"
        },
        score:94,
        evidence:[
          "provisional exact title and Blogger label"
        ],
        ambiguous:false
      });
    }

    /*
     * No usable title artist:
     * promote the strongest non-genre Blogger label that is repeatedly
     * present in the article body.
     */
    if(!matches.length){
      var bodyLabels=labels.map(function(label){
        var normalized=eeNorm_(label),
            mentions=normalized
              ? normalizedBody.split(normalized).length-1
              : 0;

        return {
          name:String(label||"").trim(),
          normalized:normalized,
          mentions:mentions
        };
      }).filter(function(value){
        return value.name &&
          value.mentions>=2 &&
          !eeIdentityNonArtist_(value.name,structuralLabels) &&
          !ambiguousWords[value.normalized];
      }).sort(function(a,b){
        return b.mentions-a.mentions ||
          a.normalized.localeCompare(b.normalized);
      });

      if(bodyLabels.length){
        var bodyArtist=bodyLabels[0];

        matches.push({
          artist:{
            canonicalName:bodyArtist.name,
            slug:bodyArtist.normalized
              .replace(/[^a-z0-9]+/g,"-")
              .replace(/^-|-$/g,""),
            aliases:[],
            articleIds:[],
            ambiguityClass:"provisional"
          },
          score:93,
          evidence:[
            "body-corroborated Blogger artist label",
            "repeated body mentions: "+
              String(bodyArtist.mentions)
          ],
          ambiguous:false
        });
      }
    }
  }

  var excludedArtists={};
  ((override||{}).excludedArtists||[]).forEach(function(name){
    excludedArtists[eeNorm_(name)]=true;
  });
  if(Object.keys(excludedArtists).length){
    matches=matches.filter(function(item){
      return !excludedArtists[
        eeNorm_(((item||{}).artist||{}).canonicalName||"")
      ];
    });
  }

  matches.sort(function(a,b){
    return b.score-a.score ||
      a.artist.canonicalName.localeCompare(
        b.artist.canonicalName
      );
  });

  var articleType=
    /playlist/i.test(title) ||
    labels.some(function(label){
      return /playlist/i.test(label);
    })
      ?"playlist"
      :/obituary|r\.i\.p\./i.test(title)
        ?"obituary"
        :/interview/i.test(title)
          ?"interview"
          :/@/.test(title)
            ?"concert_review"
            :/album review/i.test(title)
              ?"album_review"
              :"other";

  /*
   * Structured review titles provide an authoritative primary subject:
   *     Artist @ Venue, City - Date
   *     Album Review: Artist - Album
   *
   * Other entities can legitimately be associated with the same article,
   * but an article-index association alone must not promote them to primary
   * artist status when the title identifies one exact artist.
   */
  if(
    (articleType==="concert_review"||articleType==="album_review") &&
    !authoritativeOverride
  ){
    var structuredTitleSubject=eeTitleArtistCandidate_(title),
        structuredTitleNorm=eeNorm_(structuredTitleSubject);

    if(structuredTitleNorm){
      var exactStructuredMatches=matches.filter(function(item){
        return eeUnique_(
          [item.artist.canonicalName]
            .concat(item.artist.aliases||[])
            .concat(item.artist.alternateSpellings||[])
        ).some(function(name){
          return eeNorm_(name)===structuredTitleNorm;
        });
      });

      if(exactStructuredMatches.length){
        matches=exactStructuredMatches;
      }
    }
  }

  return {
    schemaVersion:1,
    analysisVersion:2,
    postId:postId,
    canonicalUrl:post.url||"",
    primaryArtistKeys:matches.map(function(item){
      return item.artist.slug;
    }),
    primaryArtists:matches.map(function(item){
      return item.artist.canonicalName;
    }),
    people:[],
    identityConfidence:matches.length
      ?(matches[0].score>=105?"HIGH":"MEDIUM")
      :"NONE",
    identityEvidence:matches.map(function(item){
      return {
        artistKey:item.artist.slug,
        evidence:item.evidence
      };
    }),
    ambiguous:matches.some(function(item){
      return item.ambiguous;
    }),
    articleType:articleType
  };
}

function eeNamedSheet_(name,header) {
  var settings=eeAppleSettings_();if(!settings.spreadsheetId)throw new Error("EE_APPLE_SPREADSHEET_ID is not configured");
  var spreadsheet=SpreadsheetApp.openById(settings.spreadsheetId),sheet=spreadsheet.getSheetByName(name)||spreadsheet.insertSheet(name);
  if(sheet.getLastRow()===0)sheet.appendRow(header);
  return sheet;
}

function eeAcquireWorkerLease_(name,ttlMs) {
  var lock=LockService.getScriptLock();lock.waitLock(30000);
  try{var properties=PropertiesService.getScriptProperties(),key="EE_APPLE_LEASE_"+name,until=Number(properties.getProperty(key)||0);if(until>Date.now())return false;properties.setProperty(key,String(Date.now()+ttlMs));return true;}finally{lock.releaseLock();}
}
function eeReleaseWorkerLease_(name) {var lock=LockService.getScriptLock();lock.waitLock(30000);try{PropertiesService.getScriptProperties().deleteProperty("EE_APPLE_LEASE_"+name);}finally{lock.releaseLock();}}

function eeArticleIdentitySheet_() {return eeNamedSheet_("Apple Article Identity",["postId","canonicalUrl","analyzedAt","analysisVersion","primaryArtistKeys","primaryArtists","confidence","ambiguous","evidenceJson","articleType"]);}
var EE_APPLE_ARTIST_TRANSIENT_RETRY_LIMIT=3;
var EE_APPLE_ARTIST_DEFERRED_RETRY_MS=6*60*60*1000;
var EE_APPLE_CLEAR_IDENTITY_RETRY_MS=15*60*1000;
var EE_APPLE_IDENTITY_RESOLVER_VERSION=7;
function eeArtistClearCanonical_(artist){return String((artist||{}).ambiguityClass||"")==="distinctive";}
function eeArtistHasConflictingApprovedId_(record) {
  if(!record || !record.appleArtistId) return false;

  var subject=eeNorm_(record.canonicalName||""),
      registryArtist=(eeArtistRegistry_().artists||[]).filter(function(artist){
        return String(artist.slug||"")===String(record.artistKey||"") ||
          eeNorm_(artist.canonicalName||"")===subject;
      })[0]||null,
      registryId=String((registryArtist||{}).appleArtistId||"");

  if(
    registryId &&
    registryId!==String(record.appleArtistId)
  )return true;

  var approved=eeUnique_(
    eeIdentityMappings_().filter(function(mapping){
      return eeNorm_(mapping.alias)===subject &&
        (mapping.status==="APPROVED" ||
         mapping.status==="VERIFIED");
    }).map(function(mapping){
      return String(mapping.artistId||"");
    }).filter(Boolean)
  );

  return approved.length===1 &&
    approved[0]!==String(record.appleArtistId);
}
function eeArtistNeedsIdentityResolution_(record){
  if(!record)return true;
  if(eeArtistHasConflictingApprovedId_(record))return true;
  var status=String(record.status||"");
  if(status==="RESOLVED"&&!String(record.appleArtistId||""))return true;
  if(status==="UNRESOLVED")return true;
  return (status==="ERROR"||status==="AMBIGUOUS"||status==="RELATED")&&
    Math.max(0,Number(record.identityResolverVersion||0))<
      EE_APPLE_IDENTITY_RESOLVER_VERSION;
}

function eeArtistNeedsResolverRevalidation_(record){
  if(!record)return false;

  return String(record.status||"")==="RESOLVED" &&
    Math.max(0,Number(record.identityResolverVersion||0))<
      EE_APPLE_IDENTITY_RESOLVER_VERSION;
}

function eeArtistCatalogueSheet_() {
  var header=["artistKey","canonicalName","registrySchemaVersion","catalogueSchemaVersion","appleArtistId","musicBrainzId","identityConfidence","status","catalogueJson","generatedAt","staleAfter","representativePostId","error","transientRetryCount","lastTransientError","retryAfter","identityResolverVersion"],sheet=eeNamedSheet_("Apple Artists",header);
  if(sheet.getLastColumn()<header.length){var existingColumns=sheet.getLastColumn();sheet.getRange(1,existingColumns+1,1,header.length-existingColumns).setValues([header.slice(existingColumns)]);}
  return sheet;
}

function eeUpsertRow_(sheet,key,value,rowValues) {
  var values=sheet.getDataRange().getValues(),target=values.length+1;
  for(var row=0;row<values.length;row+=1)if(String(values[row][key])===String(value)){target=row+1;break;}
  sheet.getRange(target,1,1,rowValues.length).setValues([rowValues]);return target;
}

function eePutArticleIdentity_(analysis, registry, knownArtistKeys) {
  if (typeof EE_APPLE_READ_ONLY_GENERATION !== "undefined" && EE_APPLE_READ_ONLY_GENERATION) return analysis;
  var sheet=eeArticleIdentitySheet_();
  eeUpsertRow_(sheet,0,analysis.postId,[analysis.postId,analysis.canonicalUrl,new Date().toISOString(),analysis.analysisVersion,JSON.stringify(analysis.primaryArtistKeys),JSON.stringify(analysis.primaryArtists),analysis.identityConfidence,String(analysis.ambiguous),JSON.stringify(analysis.identityEvidence),analysis.articleType]);
  registry=registry||eeArtistRegistry_();knownArtistKeys=knownArtistKeys||null;
  analysis.primaryArtistKeys.forEach(function(key,index){var artist=registry.artists.filter(function(value){return value.slug===key;})[0]||{canonicalName:analysis.primaryArtists[index],slug:key};if(knownArtistKeys&&knownArtistKeys[key])return;var existing=knownArtistKeys?null:eeGetArtistCatalogue_(key);if(existing)return;eePutArtistCatalogue_({artistKey:key,canonicalName:artist.canonicalName,status:"UNRESOLVED",representativePostId:analysis.postId,identityConfidence:"UNRESOLVED",categories:[]});if(knownArtistKeys)knownArtistKeys[key]=true;});
}

function eeGetArtistCatalogue_(artistKey) {
  var values=eeArtistCatalogueSheet_().getDataRange().getValues();
  for(var row=1;row<values.length;row+=1)if(String(values[row][0])===String(artistKey)){var payload=String(values[row][8]||""),staleAfter=String(values[row][10]||"");return {artistKey:String(values[row][0]),canonicalName:String(values[row][1]),appleArtistId:String(values[row][4]||""),musicBrainzId:String(values[row][5]||""),identityConfidence:String(values[row][6]||""),status:String(values[row][7]||""),catalogue:payload?eeDecodePayloadCell_(payload):null,generatedAt:String(values[row][9]||""),staleAfter:staleAfter,isStale:!!staleAfter&&Date.parse(staleAfter)<=Date.now(),representativePostId:String(values[row][11]||""),error:String(values[row][12]||""),transientRetryCount:Math.max(0,Number(values[row][13]||0)),lastTransientError:String(values[row][14]||""),retryAfter:String(values[row][15]||""),identityResolverVersion:Math.max(0,Number(values[row][16]||0))};}
  return null;
}

function eePutArtistCatalogue_(record) {
  var sheet=eeArtistCatalogueSheet_(),now=new Date(),generated=record.generatedAt||now.toISOString(),stale=record.staleAfter||new Date(now.getTime()+30*86400000).toISOString();
  var catalogue={schemaVersion:1,generationVersion:EE_APPLE_CONFIG.generationVersion,artistKey:record.artistKey,canonicalName:record.canonicalName,categories:record.categories||[]};
  if(record.enrichment)catalogue.enrichment=record.enrichment;
  if(record.recommendationProvenance)catalogue.recommendationProvenance=record.recommendationProvenance;
  eeUpsertRow_(sheet,0,record.artistKey,[record.artistKey,record.canonicalName,1,1,record.appleArtistId||"",record.musicBrainzId||"",record.identityConfidence||"",record.status||"UNRESOLVED",eeEncodePayloadCell_(catalogue),generated,stale,record.representativePostId||"",record.error||"",Math.max(0,Number(record.transientRetryCount||0)),record.lastTransientError||"",record.retryAfter||"",Math.max(0,Number(record.identityResolverVersion||EE_APPLE_IDENTITY_RESOLVER_VERSION))]);
}

function eeGenreFallbackCatalog_() {
  return {
    "rock":{
      term:"rock music",
      accepted:["rock"]
    },
    "hard rock":{
      term:"hard rock",
      accepted:["hard rock","rock"]
    },
    "classic rock":{
      term:"classic rock",
      accepted:["rock"]
    },
    "alternative rock":{
      term:"alternative rock",
      accepted:["alternative","rock"]
    },
    "indie rock":{
      term:"indie rock",
      accepted:["alternative","rock"]
    },
    "progressive rock":{
      term:"progressive rock",
      accepted:["rock"]
    },
    "prog":{
      term:"progressive rock",
      accepted:["rock"]
    },
    "blues":{
      term:"blues music",
      accepted:["blues"]
    },
    "blues rock":{
      term:"blues rock",
      accepted:["blues","rock"]
    },
    "metal":{
      term:"metal music",
      accepted:["metal"]
    },
    "heavy metal":{
      term:"heavy metal",
      accepted:["metal"]
    },
    "death metal":{
      term:"death metal",
      accepted:["metal"]
    },
    "black metal":{
      term:"black metal",
      accepted:["metal"]
    },
    "thrash metal":{
      term:"thrash metal",
      accepted:["metal"]
    },
    "doom metal":{
      term:"doom metal",
      accepted:["metal"]
    },
    "punk":{
      term:"punk rock",
      accepted:["punk","alternative","rock"]
    },
    "punk rock":{
      term:"punk rock",
      accepted:["punk","alternative","rock"]
    },
    "hardcore":{
      term:"hardcore punk",
      accepted:["punk","alternative","rock"]
    },
    "pop":{
      term:"pop music",
      accepted:["pop"]
    },
    "jazz":{
      term:"jazz music",
      accepted:["jazz"]
    },
    "country":{
      term:"country music",
      accepted:["country"]
    },
    "folk":{
      term:"folk music",
      accepted:["folk","singer songwriter"]
    },
    "americana":{
      term:"americana music",
      accepted:["americana","country","folk"]
    },
    "electronic":{
      term:"electronic music",
      accepted:["electronic","lectronique","dance"]
    },
    "electronica":{
      term:"electronica",
      accepted:["electronic","lectronique","dance"]
    },
    "hip hop":{
      term:"hip hop",
      accepted:["hip hop","rap"]
    },
    "hip-hop":{
      term:"hip hop",
      accepted:["hip hop","rap"]
    },
    "rap":{
      term:"rap music",
      accepted:["rap","hip hop"]
    },
    "r&b":{
      term:"r&b music",
      accepted:["r b","soul"]
    },
    "soul":{
      term:"soul music",
      accepted:["soul","r b"]
    },
    "funk":{
      term:"funk music",
      accepted:["funk","soul","r b"]
    },
    "reggae":{
      term:"reggae music",
      accepted:["reggae"]
    },
    "ska":{
      term:"ska music",
      accepted:["ska","reggae"]
    }
  };
}

function eeGenreFallbackSpecs_(post) {
  var map=eeGenreFallbackCatalog_(),
      found=[],
      seen={};

  (post.labels||[]).forEach(function(label){
    var normalized=eeNorm_(label);

    if(!map[normalized]||seen[normalized])return;

    seen[normalized]=true;

    found.push({
      label:String(label||""),
      normalized:normalized,
      term:map[normalized].term,
      accepted:map[normalized].accepted,
      source:"ARTICLE_GENRE_LABEL"
    });
  });

  return found.slice(0,2);
}

function eeContentGenreFallbackSpecs_(post) {
  var map=eeGenreFallbackCatalog_(),
      title=eeNorm_(String(post.title||"")),
      body=eeNorm_(
        String(post.content||"")
          .replace(/<[^>]+>/g," ")
          .replace(/&nbsp;|&#160;/gi," ")
      ),
      ranked=[];

  function occurrences(text,phrase) {
    var needle=eeNorm_(phrase);
    if(!needle)return 0;

    return (
      (" "+String(text||"")+" ")
        .split(" "+needle+" ")
        .length-1
    );
  }

  Object.keys(map).forEach(function(name){
    var normalized=eeNorm_(name),
        titleHits=occurrences(title,normalized),
        bodyHits=occurrences(body,normalized);

    if(!titleHits&&!bodyHits)return;

    /*
     * Title evidence is strongest.
     * Repeated body evidence can still establish a useful genre context.
     * Specific multi-word genres outrank their broad parent terms.
     */
    var specificity=
          normalized.split(" ").filter(Boolean).length-1,
        score=
          titleHits*10+
          Math.min(bodyHits,5)*2+
          specificity;

    ranked.push({
      label:name,
      normalized:normalized,
      term:map[name].term,
      accepted:map[name].accepted,
      source:"ARTICLE_CONTENT_GENRE",
      score:score
    });
  });

  ranked.sort(function(a,b){
    return b.score-a.score ||
      b.normalized.length-a.normalized.length ||
      a.normalized.localeCompare(b.normalized);
  });

  var selected=[];

  ranked.forEach(function(candidate){
    if(selected.length>=2)return;

    /*
     * Avoid returning both a specific genre and its broad parent,
     * e.g. "heavy metal" + "metal" or "hard rock" + "rock".
     */
    var redundant=selected.some(function(chosen){
      return (
        (" "+chosen.normalized+" ")
          .indexOf(" "+candidate.normalized+" ")!==-1 ||
        (" "+candidate.normalized+" ")
          .indexOf(" "+chosen.normalized+" ")!==-1
      );
    });

    if(!redundant)selected.push(candidate);
  });

  return selected;
}

function eeGenreFallbackFromSpecs_(post,specs,mode) {
  specs=specs||[];

  if(!specs.length){
    return {
      items:[],
      labels:[],
      mode:""
    };
  }

  var settings=eeAppleSettings_(),
      byId={};

  specs.forEach(function(spec){
    var response=null;

    try{
      response=eeAppleSearch_({
        term:spec.term,
        storefront:settings.storefront,
        media:"music",
        entity:"album"
      });
    }catch(error){
      if(error&&(error.retryable||eeEnrichmentTransient_(error)))throw error;
      return;
    }

    (response.results||[]).forEach(function(raw){
      var collectionId=String(raw.collectionId||""),
          title=String(raw.collectionName||""),
          creator=String(raw.artistName||""),
          canonicalUrl=String(raw.collectionViewUrl||""),
          genre=eeNorm_(raw.primaryGenreName||"");

      if(
        !collectionId ||
        !title ||
        !creator ||
        !canonicalUrl
      )return;

      var genreAccepted=spec.accepted.some(function(term){
        return genre.indexOf(eeNorm_(term))!==-1;
      });

      if(!genreAccepted)return;
      if(byId[collectionId])return;

      var tracked=eeAffiliateUrl_(
        "LISTEN",
        canonicalUrl
      );

      if(!tracked)return;

      byId[collectionId]={
        stableId:
          String(mode||"GENRE_FALLBACK").toLowerCase()+
          "-album:"+
          collectionId,
        title:title,
        canonicalAppleUrl:canonicalUrl,
        url:tracked,
        artworkUrl:String(
          raw.artworkUrl100||
          raw.artworkUrl60||
          raw.artworkUrl30||
          ""
        ),
        creator:creator,
        mediaType:"Album",
        description:String(
          raw.primaryGenreName||""
        ),
        storefront:String(
          settings.storefront||"FR"
        ).toUpperCase(),
        category:"LISTEN",
        relevanceTier:String(
          mode||"GENRE_FALLBACK"
        ),
        relevanceScore:
          mode==="CONTENT_GENRE_FALLBACK"
            ?48
            :55,
        relevanceReason:
          mode==="CONTENT_GENRE_FALLBACK"
            ?(
              'Article text supplied the genre context "'+
              spec.label+
              '".'
            )
            :(
              'Article genre label "'+
              spec.label+
              '" supplied the fallback recommendation context.'
            ),
        relationshipContext:
          mode==="CONTENT_GENRE_FALLBACK"
            ?(
              'Content-derived genre fallback: "'+
              spec.label+
              '".'
            )
            :(
              'Genre fallback from article label "'+
              spec.label+
              '".'
            ),
        price:null,
        discoverySource:spec.source||
          (
            mode==="CONTENT_GENRE_FALLBACK"
              ?"ARTICLE_CONTENT_GENRE"
              :"ARTICLE_GENRE_LABEL"
          ),
        appleArtistId:
          String(raw.artistId||"")||null,
        recommendationMode:
          mode||"GENRE_FALLBACK"
      };
    });
  });

  var items=Object.keys(byId).map(function(key){
    return byId[key];
  });

  items.sort(function(a,b){
    return Number(b.relevanceScore||0)-
      Number(a.relevanceScore||0)||
      String(a.creator||"").localeCompare(
        String(b.creator||"")
      )||
      String(a.title||"").localeCompare(
        String(b.title||"")
      );
  });

  return {
    items:items.slice(0,12),
    labels:specs.map(function(spec){
      return spec.label;
    }),
    mode:items.length
      ?String(mode||"GENRE_FALLBACK")
      :""
  };
}

function eeGenreFallbackListenGroup_(post) {
  return eeGenreFallbackFromSpecs_(
    post,
    eeGenreFallbackSpecs_(post),
    "GENRE_FALLBACK"
  );
}

function eeContentGenreFallbackListenGroup_(post) {
  return eeGenreFallbackFromSpecs_(
    post,
    eeContentGenreFallbackSpecs_(post),
    "CONTENT_GENRE_FALLBACK"
  );
}

function eeSiteFallbackListenGroup_(post) {
  /*
   * Last-resort invariant:
   * an Electric Eye article must never render an empty Apple section.
   *
   * First try to supply actual Rock catalogue items. If Apple search is
   * temporarily unavailable, provide a deterministic Apple Music Rock link.
   */
  var searched=eeGenreFallbackFromSpecs_(
    post,
    [{
      label:"Rock",
      normalized:"rock",
      term:"rock music",
      accepted:["rock"],
      source:"ELECTRIC_EYE_SITE_FALLBACK"
    }],
    "SITE_FALLBACK"
  );

  if(searched.items.length)return searched;

  var settings=eeAppleSettings_(),
      storefront=String(
        settings.storefront||"FR"
      ).toLowerCase(),
      canonicalUrl=
        "https://music.apple.com/"+
        storefront+
        "/genre/rock/21",
      tracked=eeAffiliateUrl_(
        "LISTEN",
        canonicalUrl
      )||canonicalUrl;

  return {
    items:[{
      stableId:"site-fallback:apple-music-rock",
      title:"Explore Rock on Apple Music",
      canonicalAppleUrl:canonicalUrl,
      url:tracked,
      artworkUrl:"",
      creator:"",
      mediaType:"Genre",
      description:"Rock",
      storefront:String(
        settings.storefront||"FR"
      ).toUpperCase(),
      category:"LISTEN",
      relevanceTier:"SITE_FALLBACK",
      relevanceScore:20,
      relevanceReason:
        "Electric Eye site-level music fallback.",
      relationshipContext:
        "No reliable artist or article-specific genre context was available.",
      price:null,
      discoverySource:
        "ELECTRIC_EYE_SITE_FALLBACK",
      appleArtistId:null,
      recommendationMode:"SITE_FALLBACK"
    }],
    labels:["Rock"],
    mode:"SITE_FALLBACK"
  };
}


    function eeRecommendationTheme_(post) {
  try{
    var override=
      (eeArtistRegistry_().articleOverrides||{})[
        String((post||{}).id||"")
      ]||null;
    return override&&override.recommendationTheme
      ?override.recommendationTheme
      :null;
  }catch(error){
    return null;
  }
}

function eeReviewedThemeFilms_(theme,storefront) {
  return ((theme||{}).watchItems||[]).map(function(film){
    var url=String(film.url||""),
        match=url.match(/^https:\/\/tv\.apple\.com\/([a-z]{2})\/movie\/[^/?#]+\/(umc\.cmc\.[a-z0-9]+)$/i);
    if(!match||match[1].toUpperCase()!==String(storefront||"FR").toUpperCase()||!film.title)return null;
    return {title:String(film.title),year:film.year||null,url:url,id:match[2],artworkUrl:String(film.artworkUrl||"")};
  }).filter(Boolean);
}

function eeReviewedThemePayload_(payload,registry) {
  payload=payload||{};
  registry=registry||eeArtistRegistry_();
  var override=(registry.articleOverrides||{})[String(payload.postId||"")]||{},
      theme=override.recommendationTheme||{},
      films=eeReviewedThemeFilms_(theme,payload.storefront),
      categories=payload.categories||[],
      watch=categories.filter(function(group){return group.category==="WATCH";}),
      excluded=(override.excludedArtists||[]).map(eeNorm_);
  if(theme.mode!=="THEME_PRIMARY"||!films.length||watch.length!==1||
     (payload.subject||{}).primaryArtists&&payload.subject.primaryArtists.some(function(name){return excluded.indexOf(eeNorm_(name))>=0;}))return false;
  var items=watch[0].items||[];
  return items.length===films.length&&films.every(function(film){
    return items.some(function(item){
      return item.recommendationProvenance==="THEME_WATCH"&&
        item.stableId===film.id&&item.canonicalAppleUrl===film.url&&item.title===film.title;
    });
  });
}

function eeThemeFilmArtwork_(film) {
  if(film.artworkUrl)return film.artworkUrl;
  try{
    var html=UrlFetchApp.fetch(film.url,{muteHttpExceptions:true}).getContentText(),
        tags=html.match(/<meta\b[^>]*>/gi)||[];
    for(var i=0;i<tags.length;i++){
      if(!/\b(?:property|name)=["']og:image["']/i.test(tags[i]))continue;
      var match=tags[i].match(/\bcontent=(["'])(.*?)\1/i);
      if(match){
        var image=eeAppleTvHtmlDecode_(match[2]);
        if(/^https:\/\/[^/]+\.mzstatic\.com\//i.test(image))return image;
      }
    }
  }catch(error){}
  return "";
}

function eeRecommendationThemeWatchItems_(post) {
  var theme=eeRecommendationTheme_(post);
  if(!theme)return [];

  var storefront=eeAppleSettings_().storefront,
      reviewed=eeReviewedThemeFilms_(theme,storefront);
  if(reviewed.length){
    return reviewed.map(function(film){
      var reason="Reviewed editorial theme: "+String(theme.label||film.title);
      return {stableId:film.id,title:film.title,canonicalAppleUrl:film.url,
        url:eeAffiliateUrl_("WATCH",film.url),artworkUrl:eeThemeFilmArtwork_(film),
        creator:"",mediaType:"Film",releaseDate:film.year?String(film.year):"",
        storefront:String(storefront||"FR").toUpperCase(),category:"WATCH",
        relevanceTier:"DIRECT",relevanceScore:130,relevanceReason:reason,
        relationshipContext:reason,price:null,discoverySource:"REVIEWED_THEME_FILM",
        recommendationProvenance:"THEME_WATCH",recommendationMode:"THEME_WATCH"};
    });
  }

  var queries=eeUnique_(theme.watchQueries||[]),
      maxItems=Math.max(
        0,
        Math.min(8,Number(theme.maxWatchItems||4))
      ),
      items=[],
      seen={};

  queries.forEach(function(query){
    if(items.length>=maxItems)return;

    try{
      EE_APPLE_THEME_EXACT_TITLE=String(query||"");
      eeAppleTvSearch_(
        EE_APPLE_THEME_EXACT_TITLE,
        eeAppleSettings_().storefront
      ).forEach(function(item){
        if(items.length>=maxItems)return;

        var key=String(
          item.stableId||
          item.canonicalAppleUrl||
          item.title||
          ""
        );
        if(!key||seen[key])return;
        seen[key]=true;

        item.recommendationProvenance="THEME_WATCH";
        item.recommendationMode="THEME_WATCH";
        item.relevanceScore=Math.max(
          130,
          Number(item.relevanceScore||0)
        );
        item.relevanceReason=
          "Editorial theme “"+
          String(theme.label||query)+
          "”: "+String(item.title||query)+".";
        item.relationshipContext=item.relevanceReason;
        items.push(item);
      });
    }catch(error){
      if(error&&error.retryable)throw error;
    }finally{
      EE_APPLE_THEME_EXACT_TITLE="";
    }
  });

  return items;
}

function eeDirectMultiPrimaryArticle_(post,analysis) {
  var names=eeUnique_(
    ((analysis||{}).primaryArtists||[])
      .map(function(name){return String(name||"").trim();})
      .filter(Boolean)
  );

  if(names.length<2)return false;

  var title=String((post||{}).title||"");

  return names.every(function(name){
    return eeExactEntityInText_(title,name);
  });
}

function eeSupplementaryRelatedCatalogues_(analysis) {
  var registry=eeArtistRegistry_(),
      primaryKeys={},
      primaryNames={},
      relatedNames=[],
      records=[];

  (analysis.primaryArtistKeys||[]).forEach(function(key){
    primaryKeys[String(key)]=true;
  });
  (analysis.primaryArtists||[]).forEach(function(name){
    primaryNames[eeNorm_(name)]=true;
  });

  (registry.artists||[]).forEach(function(artist){
    if(
      !primaryKeys[String(artist.slug||"")] &&
      !primaryNames[eeNorm_(artist.canonicalName||"")]
    )return;

    relatedNames=relatedNames
      .concat(artist.associatedActs||[])
      .concat(artist.sideProjects||[]);
  });

  (registry.artists||[]).forEach(function(candidate){
    if(
      primaryKeys[String(candidate.slug||"")] ||
      primaryNames[eeNorm_(candidate.canonicalName||"")]
    )return;

    var candidateRelations=[]
      .concat(candidate.associatedActs||[])
      .concat(candidate.sideProjects||[])
      .map(eeNorm_);

    if((analysis.primaryArtists||[]).some(function(name){
      return candidateRelations.indexOf(eeNorm_(name))!==-1;
    })){
      relatedNames.push(candidate.canonicalName);
    }
  });

  relatedNames=eeUnique_(relatedNames)
    .filter(function(name){
      return !primaryNames[eeNorm_(name)];
    });

  relatedNames.slice(0,6).forEach(function(name){
    var artist=(registry.artists||[]).filter(function(candidate){
          return eeNorm_(candidate.canonicalName||"")===eeNorm_(name) ||
            (candidate.aliases||[]).some(function(alias){
              return eeNorm_(alias)===eeNorm_(name);
            });
        })[0],
        record=artist?eeGetArtistCatalogue_(artist.slug):null;

    if(
      record &&
      record.status==="RESOLVED" &&
      eePayloadHasRecommendations_(record.catalogue)
    ){
      records.push({
        relationshipName:String(name),
        record:record
      });
    }
  });

  return records;
}

function eeAddSupplementaryListenItems_(
  post,
  analysis,
  primaryIds,
  groups
) {
  var added=0,
      maxSupplement=4,
      related=eeSupplementaryRelatedCatalogues_(analysis);

  related.forEach(function(entry){
    if(added>=maxSupplement)return;

    ((entry.record.catalogue||{}).categories||[])
      .filter(function(group){
        return String(group.category||"")==="LISTEN";
      })
      .forEach(function(group){
        (group.items||[]).forEach(function(item){
          if(added>=maxSupplement)return;

          var key=String(
                item.stableId||
                item.url||
                item.title||
                ""
              );

          if(!key||groups.LISTEN[key])return;

          var ranked=JSON.parse(JSON.stringify(item)),
              sourceUrl=ranked.url||ranked.canonicalAppleUrl||"",
              trackedUrl=sourceUrl
                ?eeAffiliateUrl_("LISTEN",sourceUrl)
                :"";

          if(sourceUrl&&!trackedUrl)return;
          if(trackedUrl)ranked.url=trackedUrl;

          ranked.recommendationProvenance="RELATED_ARTIST";
          ranked.recommendationMode="RELATED_ARTIST";
          ranked.relationshipContext=
            "Related artist: "+entry.relationshipName;
          ranked.relevanceScore=
            Number(ranked.relevanceScore||0)-24;

          groups.LISTEN[key]=ranked;
          added+=1;
        });
      });
  });

  if(added<maxSupplement){
    var fallback=eeGenreFallbackListenGroup_(post);

    if(!fallback.items.length)
      fallback=eeContentGenreFallbackListenGroup_(post);

    (fallback.items||[]).forEach(function(item){
      if(added>=maxSupplement)return;

      var key=String(
        item.stableId||
        item.url||
        item.title||
        ""
      );

      if(!key||groups.LISTEN[key])return;

      var ranked=JSON.parse(JSON.stringify(item));
      ranked.recommendationProvenance="GENRE_NEIGHBOR";
      ranked.recommendationMode="GENRE_NEIGHBOR";
      ranked.relationshipContext=
        ranked.relationshipContext||
        "Genre-neighbour recommendation";
      ranked.relevanceScore=
        Number(ranked.relevanceScore||0)-40;

      groups.LISTEN[key]=ranked;
      added+=1;
    });
  }

  return added;
}

function eeAssemblePayloadFromCatalogues_(post,analysis,catalogues) {
  var sourceKeys=(analysis.primaryArtistKeys||[]).slice(),
      sourceNames=(analysis.primaryArtists||[]).slice(),
      directMultiPrimary=eeDirectMultiPrimaryArticle_(post,analysis),
      multiPrimary=
        analysis.articleType==="playlist"||
        directMultiPrimary,
      authoritativeKeys=multiPrimary?sourceKeys:sourceKeys.slice(0,1),
      authoritativeNames=multiPrimary?sourceNames:sourceNames.slice(0,1),
      allowedCatalogues={};

  authoritativeKeys.forEach(function(key,index){
    allowedCatalogues[String(key)]=eeNorm_(authoritativeNames[index]||"");
  });

  catalogues=(catalogues||[]).filter(function(record){
    var expected=allowedCatalogues[String(record.artistKey||"")];
    return !!expected&&expected===eeNorm_(record.canonicalName||"");
  });

  var primaryIds=catalogues.map(function(record){
        return String(record.appleArtistId||"");
      }).filter(Boolean),
      groups={LISTEN:{},WATCH:{},READ:{}},
      articleText=
        String(post.title||"")+" "+
        String(post.content||"").replace(/<[^>]+>/g," ");

  catalogues.forEach(function(record){
    ((record.catalogue||{}).categories||[]).forEach(function(group){
      if(!groups[group.category])return;

      (group.items||[]).forEach(function(item){
        var ranked=JSON.parse(JSON.stringify(item)),
            sourceUrl=ranked.url||ranked.canonicalAppleUrl||"",
            trackedUrl=sourceUrl
              ?eeAffiliateUrl_(group.category,sourceUrl)
              :"";

        if(sourceUrl&&!trackedUrl)return;
        if(trackedUrl)ranked.url=trackedUrl;

        ranked.recommendationProvenance=
          eePrimaryRecommendationRank_(
            ranked,
            authoritativeNames,
            primaryIds
          )===0
            ?"EXACT_SUBJECT"
            :"RELATIONSHIP_BACKFILL";

        var boost=0;

        if(
          ranked.title&&
          eeExactEntityInText_(articleText,ranked.title)
        )boost+=6;

        if(
          analysis.articleType==="interview"&&
          ranked.creator&&
          eeExactEntityInText_(post.title||"",ranked.creator)
        )boost+=3;

        ranked.relevanceScore=Number(ranked.relevanceScore||0)+boost;

        var key=String(
              ranked.stableId||
              ranked.url||
              ranked.title||
              ""
            ),
            existing=groups[group.category][key];

        if(
          !existing||
          Number(ranked.relevanceScore||0)>
            Number(existing.relevanceScore||0)
        ){
          groups[group.category][key]=ranked;
        }
      });
    });
  });

  var themeWatchItems=
        eeRecommendationThemeWatchItems_(post),
      themeWatchCount=0,
      themePrimary=(eeRecommendationTheme_(post)||{}).mode==="THEME_PRIMARY";
  if(themePrimary&&themeWatchItems.length)groups.WATCH={};

  themeWatchItems.forEach(function(item){
    var key=String(
      item.stableId||
      item.canonicalAppleUrl||
      item.title||
      ""
    );
    if(!key)return;

    var existing=groups.WATCH[key];
    if(
      !existing||
      Number(item.relevanceScore||0)>
        Number(existing.relevanceScore||0)
    ){
      groups.WATCH[key]=item;
      themeWatchCount+=1;
    }
  });

  var supplementaryCount=0,
      hasNamedSubject=
        authoritativeKeys.length>0||
        authoritativeNames.length>0;

  if(hasNamedSubject){
    supplementaryCount=eeAddSupplementaryListenItems_(
      post,
      analysis,
      primaryIds,
      groups
    );
  }

  var categories=[];

  ["LISTEN","WATCH","READ"].forEach(function(category){
    var items=Object.keys(groups[category]).map(function(key){
      return groups[category][key];
    });

    items.sort(function(a,b){
      var aTheme=
            String(a.recommendationProvenance||"")==="THEME_WATCH"
              ?0:1,
          bTheme=
            String(b.recommendationProvenance||"")==="THEME_WATCH"
              ?0:1,
          aSupplement=
            /^(?:RELATED_ARTIST|GENRE_NEIGHBOR)$/.test(
              String(a.recommendationProvenance||"")
            )?1:0,
          bSupplement=
            /^(?:RELATED_ARTIST|GENRE_NEIGHBOR)$/.test(
              String(b.recommendationProvenance||"")
            )?1:0;

      return aTheme-bTheme||
        aSupplement-bSupplement||
        eePrimaryRecommendationRank_(
          a,
          authoritativeNames,
          primaryIds
        )-
        eePrimaryRecommendationRank_(
          b,
          authoritativeNames,
          primaryIds
        )||
        Number(b.relevanceScore||0)-
          Number(a.relevanceScore||0)||
        String(a.title||"").localeCompare(String(b.title||""));
    });

    if(items.length){
      categories.push({
        category:category,
        items:items
      });
    }
  });

  var fallback={items:[],labels:[],mode:""};

  if(!categories.length&&!hasNamedSubject&&!themePrimary){
    fallback=eeGenreFallbackListenGroup_(post);
  }

  if(
    !categories.length&&
    !hasNamedSubject&&!themePrimary&&
    !fallback.items.length
  ){
    fallback=eeContentGenreFallbackListenGroup_(post);
  }

  if(
    !categories.length&&
    !hasNamedSubject&&!themePrimary&&
    !fallback.items.length
  ){
    fallback=eeSiteFallbackListenGroup_(post);
  }

  if(!categories.length&&fallback.items.length){
    categories.push({
      category:"LISTEN",
      items:fallback.items
    });
  }

  var recommendationMode=
    (themePrimary&&themeWatchCount?"THEME_PRIMARY":"")||
    fallback.mode||
    (
      hasNamedSubject&&!categories.length
        ?"NAMED_SUBJECT_PENDING"
        :supplementaryCount
          ?"ARTIST_RELATIONSHIP_WITH_SUPPLEMENT"
          :"ARTIST_RELATIONSHIP"
    );

  return {
    schemaVersion:1,
    generationVersion:EE_APPLE_CONFIG.generationVersion,
    generatedAt:new Date().toISOString(),
    postId:String(post.id),
    canonicalUrl:post.url||"",
    storefront:eeAppleSettings_().storefront,
    subject:{
      title:post.title||"",
      primaryArtists:authoritativeNames,
      people:analysis.people||[]
    },
    identity:{
      level:analysis.identityConfidence,
      artistId:
        primaryIds.length===1
          ?primaryIds[0]
          :null,
      confidenceScore:
        analysis.identityConfidence==="HIGH"
          ?100
          :75
    },
    categories:categories,
    diagnostics:{
      architecture:"ARTIST_REGISTRY_V2",
      ownershipVersion:2,
      recommendationExpansionVersion:2,
      artistKeys:authoritativeKeys,
      sourceArtistKeys:sourceKeys,
      cacheHits:catalogues.length,
      supplementaryListenCount:supplementaryCount,
      themeWatchCount:themeWatchCount,
      recommendationTheme:
        (eeRecommendationTheme_(post)||{}).label||null,
      recommendationMode:recommendationMode,
      genreFallbackLabels:fallback.labels,
      emptyClassification:
        categories.length
          ?null
          :(
            hasNamedSubject
              ?"EMPTY_NAMED_SUBJECT_PENDING"
              :"EMPTY_FALLBACK_INVARIANT_BREACH"
          )
    }
  };
}

function eeReadyAuditArtistByName_(name,registry) {var needle=eeNorm_(name),matches=((registry||{}).artists||[]).filter(function(artist){return [artist.canonicalName].concat(artist.aliases||[],artist.alternateSpellings||[]).some(function(value){return eeNorm_(value)===needle;});});return matches.length===1?matches[0]:null;}

function eeReadyAuditEquivalentNames_(name,registry) {
  var artist=eeReadyAuditArtistByName_(name,registry),names=[name];if(!artist)return eeUnique_(names.map(eeNorm_));names=names.concat([artist.canonicalName],artist.aliases||[],artist.alternateSpellings||[]);
  var base=eeNorm_(artist.canonicalName).replace(/^the /,""),articleIds=artist.articleIds||[];if(/^the /.test(eeNorm_(artist.canonicalName)))names.push(base);
  ((registry||{}).artists||[]).forEach(function(candidate){var candidateBase=eeNorm_(candidate.canonicalName).replace(/^the /,"");if(base!==candidateBase||eeNorm_(candidate.canonicalName)===eeNorm_(artist.canonicalName))return;var reviewed=(candidate.articleIds||[]).some(function(id){return articleIds.indexOf(id)!==-1;});if(reviewed)names=names.concat([candidate.canonicalName],candidate.aliases||[],candidate.alternateSpellings||[]);});
  return eeUnique_(names.map(eeNorm_));
}

function eeReadyAuditTitleSubjects_(payload,registry) {
  var title=String(((payload.subject||{}).title)||""),lead=title.split(/\s+@\s+|\s+[–—-]\s+|:\s+/)[0],explicit=/\b(?:co[- ]?headlin|joint tour|double bill)\b/i.test(title),parts=explicit?lead.split(/\s+(?:and|&)\s+/i):[lead],found=[];
  parts.forEach(function(part){((registry||{}).artists||[]).forEach(function(artist){var names=[artist.canonicalName].concat(artist.aliases||[],artist.alternateSpellings||[]);if(names.some(function(name){return eeExactEntityInText_(part,name);}))found.push(artist);});});
  return found.filter(function(artist){return !/^(?:fnac|fnac forum)$/i.test(String(artist.canonicalName||""));});
}

function eeReadyAuditExplicitPersonSubject_(title) {
  var text=String(title||""),interview=text.match(/(?:interview|conversation)\s+with\s+(.+?)(?:\s*-\s*video\s*interview|\s*\(video[^)]*\)|$)/i);if(interview)return String(interview[1]).trim();var match=text.match(/^\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’.-]+(?:\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’.-]+){1,2})\s+(?:at|with|is|was|drummer|guitarist|bassist|singer|of)\b/i);return match?String(match[1]).trim():"";
}

function eeCorrectedPayloadIdentity_(payload,registry) {
  var subject=(payload.subject||{}),
      post={
        id:String(payload.postId||""),
        url:String(payload.canonicalUrl||""),
        title:String(subject.title||""),
        labels:[],
        content:""
      },
      analysis=eeFastArticleIdentity_(post,registry),
      titleArtists=eeReadyAuditTitleSubjects_(payload,registry),
      person=eeReadyAuditExplicitPersonSubject_(post.title);

  if(person&&!/^\s*(a|the)\s+/i.test(person)){
    var personArtist=eeReadyAuditArtistByName_(person,registry);
    analysis.primaryArtists=[personArtist?personArtist.canonicalName:person];
    analysis.primaryArtistKeys=[
      personArtist
        ?personArtist.slug
        :eeNorm_(person).replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"")
    ];
    analysis.ambiguous=false;
    analysis.identityConfidence="HIGH";
    return analysis;
  }

  // The READY audit already has an independent title parser. A single exact
  // title subject is sufficient here and does not require articleIds.
  if(titleArtists.length===1){
    analysis.primaryArtists=[titleArtists[0].canonicalName];
    analysis.primaryArtistKeys=[titleArtists[0].slug];
    analysis.ambiguous=false;
    analysis.identityConfidence="HIGH";
    return analysis;
  }

  if(titleArtists.length){
    var explicit=/\b(?:co[- ]?headlin|joint tour|double bill)\b/i.test(post.title);
    if(explicit){
      analysis.primaryArtists=eeUnique_(titleArtists.map(function(artist){
        return artist.canonicalName;
      }));
      analysis.primaryArtistKeys=eeUnique_(titleArtists.map(function(artist){
        return artist.slug;
      }));
      analysis.ambiguous=false;
      analysis.identityConfidence="HIGH";
    }
  }

  return analysis;
}

function eeReadyAuditRelationshipNames_(artists,registry) {
  var names=[],primary=eeUnique_((artists||[]).map(function(artist){return eeNorm_(artist.canonicalName);}).filter(Boolean));
  (artists||[]).forEach(function(artist){names=names.concat([artist.canonicalName].concat(artist.aliases||[],artist.alternateSpellings||[],artist.members||[],artist.formerMembers||[],artist.sideProjects||[],artist.associatedActs||[]));});
  ((registry||{}).artists||[]).forEach(function(artist){var related=[].concat(artist.members||[],artist.formerMembers||[],artist.sideProjects||[]).map(eeNorm_);if(primary.some(function(name){return related.indexOf(name)!==-1;}))names=names.concat([artist.canonicalName].concat(artist.aliases||[],artist.alternateSpellings||[]));});
  var profiles=[];try{profiles=eeEntityProfiles_();}catch(error){}profiles.forEach(function(profile){var profileNames=[profile.name].concat(profile.aliases||[]).map(eeNorm_),relations=[].concat(profile.members||[],profile.collaborators||[],profile.producers||[],profile.sideProjects||[],profile.relatedArtists||[]);if(primary.some(function(name){return profileNames.indexOf(name)!==-1;}))names=names.concat(profileNames,relations);if(relations.map(eeNorm_).some(function(name){return primary.indexOf(name)!==-1;}))names=names.concat(profileNames);});
  primary.forEach(function(name){names=names.concat(eeReadyAuditEquivalentNames_(name,registry));});
  return eeUnique_(names.map(eeNorm_).filter(Boolean));
}

function eeReadyAuditItemCheck_(
  item,
  category,
  allowed,
  correctedNames
) {
  item=item||{};
  category=String(
    category||item.category||""
  ).toUpperCase();

  var creator=String(item.creator||"").trim(),
      recommendationMode=String(
        item.recommendationMode||""
      ),
      legitimateFallback=
        category==="LISTEN" &&
        (
          recommendationMode==="GENRE_FALLBACK" ||
          recommendationMode==="CONTENT_GENRE_FALLBACK" ||
          recommendationMode==="SITE_FALLBACK"
        ),
      creatorAllowed=
        !creator||
        allowed.indexOf(eeNorm_(creator))!==-1,
      text=[
        item.title,
        item.description,
        item.cast,
        item.director,
        item.relationshipContext,
        item.relevanceReason
      ].join(" "),
      descriptionText=
        String(item.description||"")+" "+
        String(item.relationshipContext||"")+" "+
        String(item.relevanceReason||""),
      subjectMatch=correctedNames.some(function(name){
        var normalized=eeNorm_(name),
            title=eeNorm_(item.title||""),
            description=eeNorm_(descriptionText);

        return (
          title===normalized||
          title.indexOf(normalized+" ")===0||
          description.indexOf(
            " "+normalized+" "
          )!==-1||
          description.indexOf(
            normalized+" "
          )===0
        )&&!(
          normalized==="nails" &&
          /nine inch nails|nail biting|fingernail/i
            .test(eeNorm_(text))
        );
      });

  if(category==="READ"){
    var directCreator=correctedNames.some(
      function(name){
        return eeNorm_(creator)===eeNorm_(name);
      }
    );

    var readValid=
      directCreator||
      subjectMatch||
      /primary artist|article subject|directly concern|substantially feature/i
        .test(
          String(
            item.relationshipContext||
            item.relevanceReason||
            ""
          )
        );

    return {
      valid:readValid,
      creatorConflict:false,
      reason:readValid
        ?"READ_SUBJECT_EVIDENCE"
        :"READ_RELEVANCE_UNVERIFIED"
    };
  }

  if(category==="WATCH"){
    var valid=
      creatorAllowed||
      subjectMatch||
      /primary artist|article subject|directly concern/i
        .test(
          String(
            item.relationshipContext||
            item.relevanceReason||
            ""
          )
        );

    return {
      valid:valid,
      creatorConflict:!valid&&!!creator,
      reason:valid
        ?"WATCH_CREDIT_OR_SUBJECT_EVIDENCE"
        :"WATCH_RELEVANCE_UNVERIFIED"
    };
  }

  if(legitimateFallback){
    return {
      valid:true,
      creatorConflict:false,
      reason:"LISTEN_EXPLICIT_FALLBACK"
    };
  }

  return {
    valid:creatorAllowed,
    creatorConflict:!creatorAllowed&&!!creator,
    reason:creatorAllowed
      ?"LISTEN_CREATOR_ALLOWED"
      :"LISTEN_CREATOR_UNRELATED"
  };
}

function eeReadyAuditFinding_(payload,registry,sharedIds,artistStates,safetyContext) {
  payload=payload||{};safetyContext=safetyContext||{};var structural={},reasons=[],advisories=[],safetyBlocks=[],categoryReasons=[],subject=(payload.subject||{}),storedNames=subject.primaryArtists||[],keys=(payload.diagnostics||{}).artistKeys||[],storedId=String((payload.identity||{}).artistId||""),analysis=eeCorrectedPayloadIdentity_(payload,registry),correctedNames=analysis.primaryArtists||[],correctedKeys=analysis.primaryArtistKeys||[];
  (registry.structuralLabels||[]).forEach(function(value){structural[eeNorm_(value)]=true;});
  var correctedEquivalent=[];correctedNames.forEach(function(name){correctedEquivalent=correctedEquivalent.concat(eeReadyAuditEquivalentNames_(name,registry));});correctedEquivalent=eeUnique_(correctedEquivalent);
  storedNames.forEach(function(name){if(structural[eeNorm_(name)]&&correctedEquivalent.indexOf(eeNorm_(name))===-1)reasons.push("STRUCTURAL_PRIMARY_ARTIST:"+eeNorm_(name));});
  keys.forEach(function(key){var normalized=eeNorm_(String(key).replace(/-/g," "));if(structural[normalized]&&correctedEquivalent.indexOf(normalized)===-1)reasons.push("STRUCTURAL_ARTIST_KEY:"+String(key));});
  var correctedArtists=correctedKeys.map(function(key){return (registry.artists||[]).filter(function(artist){return String(artist.slug)===String(key);})[0];}).filter(Boolean),reviewedIds=eeUnique_(correctedArtists.map(function(artist){return String(artist.appleArtistId||"");}).filter(Boolean));
  var storedIdentity=eeUnique_(storedNames.map(function(name){var equivalents=eeReadyAuditEquivalentNames_(name,registry);return equivalents.indexOf(eeNorm_(name))!==-1&&equivalents.some(function(value){return correctedEquivalent.indexOf(value)!==-1;})?equivalents.filter(function(value){return correctedEquivalent.indexOf(value)!==-1;})[0]:eeNorm_(name);})).sort(),correctedIdentity=eeUnique_(correctedNames.map(eeNorm_)).sort();if(correctedIdentity.length&&storedIdentity.join("|")!==correctedIdentity.join("|"))reasons.push("STORED_PRIMARY_ARTISTS_CONFLICT_WITH_CORRECTED_IDENTITY");
  if(keys.length===storedNames.length)keys.forEach(function(key,index){var artist=(registry.artists||[]).filter(function(value){return String(value.slug)===String(key);})[0];if(artist&&eeNorm_(artist.canonicalName)!==eeNorm_(storedNames[index]))reasons.push("ARTIST_KEY_CANONICAL_NAME_CONFLICT:"+String(key));});
  if(storedId&&reviewedIds.length&&reviewedIds.indexOf(storedId)===-1)reasons.push("APPLE_ARTIST_ID_CONFLICT:"+storedId+":"+reviewedIds.join(","));
  if(storedId&&sharedIds[storedId]&&sharedIds[storedId].length>1)advisories.push("APPLE_ID_SHARED_ACROSS_UNRELATED_ARTISTS:"+storedId);
  if(storedId==="452501576"&&!correctedNames.some(function(name){return eeNorm_(name)==="the sheepdogs";}))reasons.push("SHEEPDOGS_APPLE_ID_UNRELATED_IDENTITY");
  var items=[],conflicts=[];(payload.categories||[]).forEach(function(group){(group.items||[]).forEach(function(item){items.push(item);});});var creators=eeUnique_(items.map(function(item){return String(item.creator||"").trim();}).filter(Boolean)),itemAppleIds=eeUnique_(items.map(function(item){return String(item.appleArtistId||"");}).filter(Boolean)),allowed=eeReadyAuditRelationshipNames_(correctedArtists,registry);(payload.categories||[]).forEach(function(group){(group.items||[]).forEach(function(item){var check=eeReadyAuditItemCheck_(item,group.category,allowed,correctedNames);categoryReasons.push(String(group.category||"").toUpperCase()+":"+check.reason+":"+String(item.title||item.stableId||""));if(correctedNames.length&&!check.valid){reasons.push(String(group.category||"").toUpperCase()+"_RECOMMENDATION_RELEVANCE_CONFLICT:"+String(item.title||item.stableId||""));if(check.creatorConflict)conflicts.push(String(item.creator||""));}});});conflicts=eeUnique_(conflicts);
  if(reviewedIds.length&&itemAppleIds.length&&itemAppleIds.every(function(id){return reviewedIds.indexOf(id)===-1;}))reasons.push("ALL_RECOMMENDATION_APPLE_IDS_CONFLICT");
  if(creators.length&&conflicts.length===creators.length&&correctedNames.length)reasons.push("ALL_RECOMMENDATION_CREATORS_CONFLICT_WITH_PRIMARY");
  if(correctedNames.length)conflicts.forEach(function(creator){reasons.push("RECOMMENDATION_CREATOR_CONFLICT:"+creator);});
  conflicts.forEach(function(creator){var creatorNorm=eeNorm_(creator);if(correctedNames.some(function(name){var primary=eeNorm_(name);return primary&&creatorNorm&&(primary.indexOf(creatorNorm)!==-1||creatorNorm.indexOf(primary)!==-1);} ))reasons.push("LEXICAL_IDENTITY_COLLISION:"+creator);});
  if(Number(safetyContext.duplicateCount||0)>1)safetyBlocks.push("DUPLICATE_READY_ROW");if(!correctedNames.length||analysis.ambiguous||String(analysis.identityConfidence||"")==="LOW")safetyBlocks.push("CORRECTED_IDENTITY_NOT_TRUSTWORTHY");
  reasons=eeUnique_(reasons);advisories=eeUnique_(advisories);safetyBlocks=eeUnique_(safetyBlocks);categoryReasons=eeUnique_(categoryReasons);var objective=reasons.length>0,storedNorm=storedIdentity,correctedNorm=correctedIdentity,coherent=!!correctedNorm.length&&storedNorm.join("|")===correctedNorm.join("|")&&eeUnique_(keys.map(String)).sort().join("|")===eeUnique_(correctedKeys.map(String)).sort().join("|"),ambiguous=!objective&&(!correctedNames.length||(analysis.ambiguous&&!coherent)||safetyBlocks.indexOf("DUPLICATE_READY_ROW")!==-1);if(ambiguous)reasons.push(safetyBlocks.indexOf("DUPLICATE_READY_ROW")!==-1?"DUPLICATE_READY_ROW":(correctedNames.length?"ARTICLE_IDENTITY_AMBIGUOUS":"ARTICLE_IDENTITY_UNRESOLVED"));var categories={};(payload.categories||[]).forEach(function(group){categories[String(group.category||"")]=(group.items||[]).length;});var pending=correctedKeys.some(function(key){var state=artistStates[String(key)]||{};return state.enrichmentStatus!=="FULL";});var enrichment=!objective&&!ambiguous&&!!categories.LISTEN&&(!categories.WATCH||!categories.READ)&&pending;
  var classification=objective?"CONTAMINATED":ambiguous?"AMBIGUOUS":enrichment?"ENRICHMENT_CANDIDATE":"CLEAN",repairableReason=reasons.some(function(reason){return /^(?:STRUCTURAL_|STORED_PRIMARY_ARTISTS_CONFLICT|ARTIST_KEY_CANONICAL_NAME_CONFLICT|APPLE_ARTIST_ID_CONFLICT|SHEEPDOGS_APPLE_ID_UNRELATED_IDENTITY|ALL_RECOMMENDATION_)/.test(reason);}),autoSafe=classification==="CONTAMINATED"&&correctedNames.length>0&&!analysis.ambiguous&&!safetyBlocks.length&&repairableReason;
  return {classification:classification,postId:String(payload.postId||""),canonicalUrl:String(payload.canonicalUrl||""),title:String(subject.title||""),storedPrimaryArtists:storedNames,correctedPrimaryArtists:correctedNames,artistKeys:keys,storedAppleArtistId:storedId,recommendationCreators:creators,conflictingCreators:conflicts,reasons:reasons,categoryReasons:categoryReasons,safetyBlocks:safetyBlocks,advisories:advisories,replacementPreview:{status:"NOT_GENERATED_IN_READ_ONLY_AUDIT",primaryArtists:correctedNames,recommendationCreators:{LISTEN:[],WATCH:[],READ:[]},validation:"DEFERRED_TO_WRITE_MODE"},proposedAction:classification==="CONTAMINATED"?(autoSafe?"REGENERATE_REVIEWED_QUALITY":"MANUAL_REVIEW"):classification==="ENRICHMENT_CANDIDATE"?"CONTINUE_INCREMENTAL_ENRICHMENT":classification==="AMBIGUOUS"?"MANUAL_REVIEW":"NONE",automaticRepairSafe:autoSafe};
}

function eeReadyAuditReplacementPreview_(finding,existing,registry) {var preview={regenerationAttempted:true,regenerationSucceeded:false,correctedPrimaryArtists:[],artistKeys:[],canonicalIdentity:null,LISTEN:{creators:[],titles:[]},WATCH:{creators:[],titles:[]},READ:{creators:[],titles:[]},validationPassed:false,validationFailures:[],wouldWrite:false};try{EE_APPLE_READ_ONLY_GENERATION=true;var post=eeFetchPostById_(finding.postId),candidate=eeGeneratePayload_(post);candidate=eeMergeValidatedRepairItems_(candidate,existing,registry);preview.correctedPrimaryArtists=(candidate.subject||{}).primaryArtists||[];preview.artistKeys=(candidate.diagnostics||{}).artistKeys||[];preview.canonicalIdentity=candidate.identity||null;(candidate.categories||[]).forEach(function(group){var key=String(group.category||"").toUpperCase();if(!preview[key])return;(group.items||[]).forEach(function(item){preview[key].creators.push(String(item.creator||item.publisher||item.narrator||""));preview[key].titles.push(String(item.title||""));});});var failures=[];if(!eePayloadHasRecommendations_(candidate))failures.push("NO_RECOMMENDATIONS");var issues=eeReadyQualityIssues_(candidate,registry);if(issues.length)failures=failures.concat(issues);preview.validationFailures=eeUnique_(failures);preview.validationPassed=!preview.validationFailures.length;preview.regenerationSucceeded=true;preview.wouldWrite=preview.validationPassed;}catch(error){preview.validationFailures=[String(error&&error.code||error&&error.message||error)];}finally{EE_APPLE_READ_ONLY_GENERATION=false;}return preview;}

var EE_READY_AUDIT_PREVIEW=false,EE_APPLE_AUDIT_SKIP_PREVIEW=false;
function eeRepairOneReadyPayload_(postId,dryRun) {postId=String(postId||"");var post=eeFetchPostById_(postId),old=eeGetPayload_(postId),previous=EE_APPLE_READ_ONLY_GENERATION;try{EE_APPLE_READ_ONLY_GENERATION=!!dryRun;var candidate=eeGeneratePayload_(post),valid=eePayloadHasRecommendations_(candidate)&&!eeReadyQualityIssues_(candidate,eeArtistRegistry_()).length,result={postId:postId,title:post.title,primaryIdentity:(candidate.subject||{}).primaryArtists||[],categories:{LISTEN:[],WATCH:[],READ:[]},validationPassed:valid,validationFailures:valid?[]:["EMPTY_OR_QUALITY_VALIDATION"],wouldWrite:false};(candidate.categories||[]).forEach(function(group){var key=String(group.category||"").toUpperCase();if(!result.categories[key])return;(group.items||[]).forEach(function(item){result.categories[key].push({creator:String(item.creator||item.publisher||item.narrator||""),title:String(item.title||"")});});});if(!dryRun&&valid&&old&&eePayloadHasRecommendations_(old)){eePutReviewedQualityRepair_(post,candidate);result.wouldWrite=true;}console.log(JSON.stringify(result));return result;}catch(error){if(!dryRun){}throw error;}finally{EE_APPLE_READ_ONLY_GENERATION=previous;}}
function eePreviewMegadethRepair(){return eeRepairOneReadyPayload_("1192519423230597107",true);}
function eeWriteMegadethRepair(){return eeRepairOneReadyPayload_("1192519423230597107",false);}
function eePreviewAlterBridgeRepair(){return eeRepairOneReadyPayload_("2600498605111547283",true);}
function eeWriteAlterBridgeRepair(){return eeRepairOneReadyPayload_("2600498605111547283",false);}
function eePreviewKreatorRepair(){return eeRepairOneReadyPayload_("475473061760068991",true);}
function eeWriteKreatorRepair(){return eeRepairOneReadyPayload_("475473061760068991",false);}
function eeReadyAuditReplacementPreviewLegacy_(finding,existing,registry) {var p={regenerationAttempted:true,regenerationSucceeded:false,correctedPrimaryArtists:[],LISTEN:{creators:[],titles:[]},WATCH:{creators:[],titles:[]},READ:{creators:[],titles:[]},validationPassed:false,validationFailures:[],wouldWrite:false};try{EE_READY_AUDIT_PREVIEW=true;var candidate=eeMergeValidatedRepairItems_(eeGeneratePayload_(eeFetchPostById_(finding.postId)),existing||{},registry);p.regenerationSucceeded=true;p.correctedPrimaryArtists=(candidate.subject||{}).primaryArtists||[];(candidate.categories||[]).forEach(function(g){var k=String(g.category||"").toUpperCase();if(!p[k])return;(g.items||[]).forEach(function(i){p[k].creators.push(String(i.creator||i.publisher||i.narrator||""));p[k].titles.push(String(i.title||""));});});p.validationFailures=eeReadyQualityIssues_(candidate,registry);p.validationPassed=!p.validationFailures.length;p.wouldWrite=p.validationPassed;}catch(e){p.validationFailures=[String(e&&e.code||e&&e.message||e)];}finally{EE_READY_AUDIT_PREVIEW=false;}return p;}
function eeRepairContaminatedReadyPayloadsBatch_(startIndex,maxCandidates) {
  startIndex=Math.max(0,Number(startIndex||0));
  maxCandidates=Math.max(1,Math.min(1,Number(maxCandidates||1)));

  EE_APPLE_AUDIT_SKIP_PREVIEW=true;
  var audit;
  try{
    audit=eeAuditContaminatedReadyPayloads();
  }finally{
    EE_APPLE_AUDIT_SKIP_PREVIEW=false;
  }

  var candidates=audit.findings.filter(function(value){
        return value.classification==="CONTAMINATED" &&
          value.automaticRepairSafe;
      }),
      slice=candidates.slice(startIndex,startIndex+maxCandidates),
      rows=[],
      wouldWrite=0,
      failures=0,
      registry=eeArtistRegistry_();

  slice.forEach(function(finding){
    var preview=eeReadyAuditReplacementPreview_(
          finding,
          finding,
          registry
        ),
        summary={
          postId:finding.postId,
          title:finding.title,
          correctedPrimaryArtists:preview.correctedPrimaryArtists,
          categories:{
            LISTEN:{
              count:(preview.LISTEN.titles||[]).length,
              creators:eeUnique_(preview.LISTEN.creators||[]).slice(0,12)
            },
            WATCH:{
              count:(preview.WATCH.titles||[]).length,
              creators:eeUnique_(preview.WATCH.creators||[]).slice(0,12)
            },
            READ:{
              count:(preview.READ.titles||[]).length,
              creators:eeUnique_(preview.READ.creators||[]).slice(0,12)
            }
          },
          validationPassed:preview.validationPassed,
          wouldWrite:preview.wouldWrite,
          regenerationFailure:preview.validationFailures
        };

    rows.push(summary);

    if(preview.wouldWrite)wouldWrite+=1;
    if(!preview.regenerationSucceeded)failures+=1;
  });

  var result={
    startIndex:startIndex,
    processed:slice.length,
    nextIndex:startIndex+slice.length,
    hasMore:startIndex+slice.length<candidates.length,
    totalCandidates:candidates.length,
    batchSize:maxCandidates,
    wouldWrite:wouldWrite,
    regenerationFailures:failures,
    rows:rows
  };

  console.log(JSON.stringify(result));
  return result;
}

function eeReadyRepairFailures_() {
  var raw=PropertiesService.getScriptProperties()
    .getProperty("EE_APPLE_READY_REPAIR_FAILURES")||"{}";
  try{
    var parsed=JSON.parse(raw);
    return parsed&&typeof parsed==="object"?parsed:{};
  }catch(error){
    return {};
  }
}

function eeSaveReadyRepairFailures_(failures) {
  PropertiesService.getScriptProperties().setProperty(
    "EE_APPLE_READY_REPAIR_FAILURES",
    JSON.stringify(failures||{})
  );
}

function eeReadyRepairContinuation_() {
  return {
    scheduled:false,
    productionTrigger:"eeDiscoverArtistsWorker",
    message:"Run eeRunReadyRepairWorker manually for another bounded repair batch."
  };
}

function eeReadyRepairWorkerStatus() {
  var props=PropertiesService.getScriptProperties(),
      failures=eeReadyRepairFailures_(),
      permanent=0,
      retrying=0;

  Object.keys(failures).forEach(function(postId){
    if(Number((failures[postId]||{}).count||0)>=3)permanent+=1;
    else retrying+=1;
  });

  var result={
    active:props.getProperty("EE_APPLE_READY_REPAIR_ACTIVE")==="1",
    repaired:Number(
      props.getProperty("EE_APPLE_READY_REPAIR_REPAIRED")||0
    ),
    runs:Number(
      props.getProperty("EE_APPLE_READY_REPAIR_RUNS")||0
    ),
    permanentlySkipped:permanent,
    retrying:retrying
  };

  console.log(JSON.stringify(result));
  return result;
}

function eeStopReadyRepairWorker() {
  var props=PropertiesService.getScriptProperties();
  props.setProperty("EE_APPLE_READY_REPAIR_ACTIVE","0");

  var result={
    status:"STOPPED",
    worker:eeReadyRepairWorkerStatus()
  };

  console.log(JSON.stringify(result));
  return result;
}

function eeStartReadyRepairWorker() {
  var props=PropertiesService.getScriptProperties();

  props.setProperty("EE_APPLE_READY_REPAIR_ACTIVE","1");
  props.setProperty("EE_APPLE_READY_REPAIR_REPAIRED","0");
  props.setProperty("EE_APPLE_READY_REPAIR_RUNS","0");
  props.deleteProperty("EE_APPLE_READY_REPAIR_FAILURES");

  return eeRunReadyRepairWorker();
}

function eeRunReadyRepairWorker() {
  var props=PropertiesService.getScriptProperties();

  if(props.getProperty("EE_APPLE_READY_REPAIR_ACTIVE")!=="1"){
    return {
      status:"STOPPED",
      message:"READY repair worker is not active."
    };
  }

  var lock=LockService.getScriptLock();

  if(!lock.tryLock(5000)){
    return {
      status:"BUSY",
      message:"Another READY repair worker execution is active.",
      continuation:eeReadyRepairContinuation_()
    };
  }

  var started=Date.now(),
      processed=0,
      repairedThisRun=0,
      failuresThisRun=0,
      skippedThisRun=0,
      rows=[];

  try{
    var previousSkip=EE_APPLE_AUDIT_SKIP_PREVIEW,
        audit;

    EE_APPLE_AUDIT_SKIP_PREVIEW=true;

    try{
      audit=eeAuditContaminatedReadyPayloads();
    }finally{
      EE_APPLE_AUDIT_SKIP_PREVIEW=previousSkip;
    }

    var failures=eeReadyRepairFailures_(),
        registry=eeArtistRegistry_(),
        candidates=audit.findings.filter(function(finding){
          if(
            finding.classification!=="CONTAMINATED" ||
            !finding.automaticRepairSafe
          ){
            return false;
          }

          var prior=failures[String(finding.postId)]||{};
          return Number(prior.count||0)<3;
        });

    if(!candidates.length){
      props.setProperty("EE_APPLE_READY_REPAIR_ACTIVE","0");

      var finished={
        status:"COMPLETE",
        repaired:Number(
          props.getProperty("EE_APPLE_READY_REPAIR_REPAIRED")||0
        ),
        runs:Number(
          props.getProperty("EE_APPLE_READY_REPAIR_RUNS")||0
        ),
        permanentlySkipped:Object.keys(failures).filter(function(postId){
          return Number((failures[postId]||{}).count||0)>=3;
        }).length,
        remainingAutomaticRepairSafe:0
      };

      console.log(JSON.stringify(finished));
      return finished;
    }

    for(var i=0;i<candidates.length;i+=1){
      if(processed>=2)break;

      if(processed>0 && Date.now()-started>180000)break;

      var finding=candidates[i],
          postId=String(finding.postId||""),
          row={
            postId:postId,
            title:finding.title,
            status:"PRESERVED_READY"
          };

      processed+=1;

      try{
        var existing=eeGetPayload_(postId);

        if(!existing || !eePayloadHasRecommendations_(existing)){
          throw new Error("EXISTING_READY_PAYLOAD_MISSING");
        }

        var post=eeFetchPostById_(postId),
            previousReadOnly=EE_APPLE_READ_ONLY_GENERATION,
            candidate;

        try{
          EE_APPLE_READ_ONLY_GENERATION=true;
          candidate=eeGeneratePayload_(post);
        }finally{
          EE_APPLE_READ_ONLY_GENERATION=previousReadOnly;
        }

        candidate=eeMergeValidatedRepairItems_(
          candidate,
          existing,
          registry
        );

        if(!eePayloadHasRecommendations_(candidate)){
          throw new Error("NO_RECOMMENDATIONS");
        }

        var qualityIssues=eeReadyQualityIssues_(candidate,registry);

        if(qualityIssues.length){
          failures[postId]={
            count:3,
            error:"QUALITY_VALIDATION_FAILED",
            details:qualityIssues.slice(0,12),
            title:finding.title
          };

          failuresThisRun+=1;
          skippedThisRun+=1;

          row.status="SKIPPED_VALIDATION";
          row.error="QUALITY_VALIDATION_FAILED";
          row.details=qualityIssues.slice(0,12);

          rows.push(row);
          continue;
        }

        eePutReviewedQualityRepair_(post,candidate);

        delete failures[postId];

        repairedThisRun+=1;

        row.status="REPAIRED";
        row.primaryArtists=
          (candidate.subject||{}).primaryArtists||[];

        row.categories={LISTEN:0,WATCH:0,READ:0};

        (candidate.categories||[]).forEach(function(group){
          var category=String(group.category||"").toUpperCase();
          if(Object.prototype.hasOwnProperty.call(row.categories,category)){
            row.categories[category]=(group.items||[]).length;
          }
        });

        rows.push(row);

      }catch(error){
        var previous=failures[postId]||{},
            count=Number(previous.count||0)+1,
            message=String(
              error&&error.code ||
              error&&error.message ||
              error
            );

        failures[postId]={
          count:count,
          error:message,
          title:finding.title
        };

        failuresThisRun+=1;

        if(count>=3)skippedThisRun+=1;

        row.status=count>=3
          ?"SKIPPED_AFTER_3_FAILURES"
          :"RETRY_LATER";
        row.error=message;
        row.failureCount=count;

        rows.push(row);
      }
    }

    eeSaveReadyRepairFailures_(failures);

    var totalRepaired=
          Number(
            props.getProperty(
              "EE_APPLE_READY_REPAIR_REPAIRED"
            )||0
          ) + repairedThisRun,
        runs=
          Number(
            props.getProperty(
              "EE_APPLE_READY_REPAIR_RUNS"
            )||0
          ) + 1;

    props.setProperty(
      "EE_APPLE_READY_REPAIR_REPAIRED",
      String(totalRepaired)
    );

    props.setProperty(
      "EE_APPLE_READY_REPAIR_RUNS",
      String(runs)
    );

    var remainingEstimate=Math.max(
      0,
      candidates.length-repairedThisRun-skippedThisRun
    );

    var result={
      status:"CONTINUING",
      processed:processed,
      repairedThisRun:repairedThisRun,
      failuresThisRun:failuresThisRun,
      repairedTotal:totalRepaired,
      run:runs,
      remainingEstimate:remainingEstimate,
      rows:rows,
      nextRunScheduled:false,
      continuation:eeReadyRepairContinuation_()
    };

    console.log(JSON.stringify(result));
    return result;

  }finally{
    lock.releaseLock();
  }
}

function eeRepairReadyPreviewBatch01(){return eeRepairContaminatedReadyPayloadsBatch_(0,1);}
function eeRepairReadyPreviewBatch02(){return eeRepairContaminatedReadyPayloadsBatch_(1,1);}
function eeRepairReadyPreviewBatch03(){return eeRepairContaminatedReadyPayloadsBatch_(2,1);}
function eeRepairReadyPreviewBatch04(){return eeRepairContaminatedReadyPayloadsBatch_(3,1);}
function eeRepairReadyPreviewBatch05(){return eeRepairContaminatedReadyPayloadsBatch_(4,1);}
function eeRepairReadyPreviewBatch06(){return eeRepairContaminatedReadyPayloadsBatch_(5,1);}
function eeRepairReadyPreviewBatch07(){return eeRepairContaminatedReadyPayloadsBatch_(6,1);}
function eeRepairReadyPreviewBatch08(){return eeRepairContaminatedReadyPayloadsBatch_(7,1);}
function eeRepairReadyPreviewBatch09(){return eeRepairContaminatedReadyPayloadsBatch_(8,1);}
function eeRepairReadyPreviewBatch10(){return eeRepairContaminatedReadyPayloadsBatch_(9,1);}
function eeRepairReadyPreviewBatch11(){return eeRepairContaminatedReadyPayloadsBatch_(10,1);}
function eeRepairReadyPreviewBatch12(){return eeRepairContaminatedReadyPayloadsBatch_(11,1);}
function eeRepairReadyPreviewBatch13(){return eeRepairContaminatedReadyPayloadsBatch_(12,1);}
function eeRepairReadyPreviewBatch14(){return eeRepairContaminatedReadyPayloadsBatch_(13,1);}
function eeRepairReadyPreviewBatch15(){return eeRepairContaminatedReadyPayloadsBatch_(14,1);}

function eeReadOnlySheet_(name) {var settings=eeAppleSettings_();if(!settings.spreadsheetId)throw new Error("EE_APPLE_SPREADSHEET_ID is not configured");var sheet=SpreadsheetApp.openById(settings.spreadsheetId).getSheetByName(name);if(!sheet)throw new Error("Missing sheet: "+name);return sheet;}

function eeAuditContaminatedReadyPayloads() {
  var registry=eeArtistRegistry_(),payloadValues=eeReadOnlySheet_("Apple Payloads").getDataRange().getValues(),artistSheet=SpreadsheetApp.openById(eeAppleSettings_().spreadsheetId).getSheetByName("Apple Artists"),artistValues=artistSheet?artistSheet.getDataRange().getValues():[],decoded=[],shared={},artistStates={};
  for(var artistRow=1;artistRow<artistValues.length;artistRow+=1){var catalogue={};try{catalogue=artistValues[artistRow][8]?eeDecodePayloadCell_(String(artistValues[artistRow][8])):{};}catch(error){}artistStates[String(artistValues[artistRow][0])]={enrichmentStatus:String(((catalogue.enrichment||{}).status)||"")};}
  for(var row=1;row<payloadValues.length;row+=1){if(String(payloadValues[row][5])!=="READY")continue;try{var payload=eeDecodePayloadCell_(String(payloadValues[row][4]||""));decoded.push(payload);var id=String((payload.identity||{}).artistId||""),identitySignature=eeUnique_(((payload.subject||{}).primaryArtists||[]).map(eeNorm_)).sort().join("|");if(id&&identitySignature){shared[id]=shared[id]||[];if(shared[id].indexOf(identitySignature)===-1)shared[id].push(identitySignature);}}catch(error){}}
  var duplicateCounts={};decoded.forEach(function(payload){var key=String(payload.postId||"");if(!key)return;duplicateCounts[key]=(duplicateCounts[key]||0)+1;});var duplicatePosts={};Object.keys(duplicateCounts).forEach(function(key){if(duplicateCounts[key]>1)duplicatePosts[key]=true;});
  var findings=[],existingById={},counts={totalReadyScanned:decoded.length,CLEAN:0,CONTAMINATED:0,ENRICHMENT_CANDIDATE:0,AMBIGUOUS:0,automaticRepairSafe:0,duplicateReadyPosts:Object.keys(duplicatePosts).length,structuralContamination:0,appleIdContradictions:0,creatorMismatches:0,lexicalCollisions:0};decoded.forEach(function(payload){var key=String(payload.postId||""),finding=eeReadyAuditFinding_(payload,registry,shared,artistStates,{duplicateCount:duplicateCounts[key]||1});existingById[key]=payload;counts[finding.classification]+=1;if(finding.automaticRepairSafe){counts.automaticRepairSafe+=1;if(!EE_APPLE_AUDIT_SKIP_PREVIEW)finding.replacementPreview=eeReadyAuditReplacementPreview_(finding,payload,registry);}counts.creatorMismatches+=finding.conflictingCreators.length;finding.reasons.forEach(function(reason){if(reason.indexOf("STRUCTURAL_")===0)counts.structuralContamination+=1;if(reason.indexOf("APPLE_")===0||reason.indexOf("SHEEPDOGS_")===0)counts.appleIdContradictions+=1;if(reason.indexOf("LEXICAL_")===0)counts.lexicalCollisions+=1;});if(finding.classification!=="CLEAN")findings.push(finding);});var result={status:"OK",dryRun:true,counts:counts,repairSafeRows:findings.filter(function(value){return value.automaticRepairSafe;}),excludedFromAutoRepair:findings.filter(function(value){return value.classification==="CONTAMINATED"&&!value.automaticRepairSafe;}).map(function(value){return {postId:value.postId,title:value.title,canonicalUrl:value.canonicalUrl,safetyBlocks:value.safetyBlocks,reasons:value.reasons,categoryReasons:value.categoryReasons};}),findings:findings};if(!EE_APPLE_AUDIT_SKIP_PREVIEW)console.log(JSON.stringify(result));return result;
}

function eeReadyQualityIssues_(payload,registry) {
  payload=payload||{};
  registry=registry||eeArtistRegistry_();

  var diagnostics=payload.diagnostics||{},
      ownershipVersion=Number(
        diagnostics.ownershipVersion||0
      );

  if(ownershipVersion<2){
    var legacy=eeReadyAuditFinding_(
      payload,
      registry,
      {},
      {}
    );

    return legacy.classification==="CONTAMINATED"
      ?legacy.reasons
      :[];
  }

  var subject=payload.subject||{},
      names=(subject.primaryArtists||[]).slice(),
      keys=(diagnostics.artistKeys||[]).slice(),
      reasons=[];

  if(!names.length&&!keys.length&&eeReviewedThemePayload_(payload,registry)&&
     (payload.categories||[]).every(function(group){return group.category==="WATCH";}))return [];

  if(!names.length||!keys.length){
    reasons.push("OWNERSHIP_IDENTITY_INCOMPLETE");
  }

  if(names.length!==keys.length){
    reasons.push("OWNERSHIP_IDENTITY_LENGTH_MISMATCH");
  }

  var artists=keys.map(function(key){
        return (registry.artists||[]).filter(
          function(artist){
            return String(artist.slug)===String(key);
          }
        )[0]||null;
      }),
      resolved=artists.filter(Boolean),
      identityId=String(
        (payload.identity||{}).artistId||""
      ),
      syntheticSingleOwner=
        names.length===1 &&
        keys.length===1 &&
        !!identityId &&
        String(keys[0])===
          eeNorm_(names[0])
            .replace(/[^a-z0-9]+/g,"-")
            .replace(/^-|-$/g,"");

  if(
    resolved.length!==keys.length &&
    !syntheticSingleOwner
  ){
    reasons.push("OWNERSHIP_ARTIST_KEY_UNRESOLVED");
  }

  keys.forEach(function(key,index){
    var artist=artists[index];

    if(
      artist &&
      names[index] &&
      eeNorm_(artist.canonicalName)!==
        eeNorm_(names[index])
    ){
      reasons.push(
        "OWNERSHIP_ARTIST_KEY_CANONICAL_NAME_CONFLICT:"+
        String(key)
      );
    }
  });

  var primaryIds=resolved.map(function(artist){
        return String(artist.appleArtistId||"");
      }).filter(Boolean);

  if(identityId)primaryIds.push(identityId);
  primaryIds=eeUnique_(primaryIds);

  var allowed=eeReadyAuditRelationshipNames_(
    resolved,
    registry
  );

  (payload.categories||[]).forEach(function(group){
    (group.items||[]).forEach(function(item){
      var provenance=String(
        (item||{}).recommendationProvenance||""
      );

      if(
        provenance==="RELATIONSHIP_BACKFILL" ||
        provenance==="RELATED_ARTIST" ||
        provenance==="GENRE_NEIGHBOR" ||
        provenance==="THEME_WATCH"
      ){
        return;
      }

      if(provenance==="EXACT_SUBJECT"){
        if(
          eePrimaryRecommendationRank_(
            item,
            names,
            primaryIds
          )!==0
        ){
          reasons.push(
            String(group.category||"").toUpperCase()+
            "_EXACT_SUBJECT_IDENTITY_CONFLICT:"+
            String(item.title||item.stableId||"")
          );
        }

        return;
      }

      var check=eeReadyAuditItemCheck_(
        item,
        group.category,
        allowed,
        names
      );

      if(!check.valid){
        reasons.push(
          String(group.category||"").toUpperCase()+
          "_RECOMMENDATION_RELEVANCE_CONFLICT:"+
          String(item.title||item.stableId||"")
        );
      }
    });
  });

  return eeUnique_(reasons);
}

function eeQualityRepairItemValid_(item,allowedNames,allowedIds) {
  var creator=eeNorm_((item||{}).creator||""),artistId=String((item||{}).appleArtistId||"");
  return !!((artistId&&allowedIds.indexOf(artistId)!==-1)||(creator&&allowedNames.indexOf(creator)!==-1));
}

function eeMergeValidatedRepairItems_(candidate,existing,registry) {
  var names=((candidate.subject||{}).primaryArtists||[]).map(eeNorm_),primaryArtists=(registry.artists||[]).filter(function(artist){return names.indexOf(eeNorm_(artist.canonicalName))!==-1;}),allowed=eeReadyAuditRelationshipNames_(primaryArtists,registry),ids=[];
  (registry.artists||[]).forEach(function(artist){if(allowed.indexOf(eeNorm_(artist.canonicalName))!==-1&&artist.appleArtistId)ids.push(String(artist.appleArtistId));});
  if((candidate.identity||{}).artistId)ids.push(String(candidate.identity.artistId));ids=eeUnique_(ids);
  var groups={};(candidate.categories||[]).forEach(function(group){groups[group.category]=group;});
  (existing.categories||[]).forEach(function(group){(group.items||[]).forEach(function(item){if(!eeQualityRepairItemValid_(item,allowed,ids))return;var target=groups[group.category]||(groups[group.category]={category:group.category,items:[]}),key=String(item.stableId||item.url||item.title||"");if(!(target.items||[]).some(function(value){return String(value.stableId||value.url||value.title||"")===key;}))target.items.push(item);});});
  Object.keys(groups).forEach(function(category){groups[category].items.sort(function(a,b){return eePrimaryRecommendationRank_(a,names,[String((candidate.identity||{}).artistId||"")])-eePrimaryRecommendationRank_(b,names,[String((candidate.identity||{}).artistId||"")])||Number(b.relevanceScore||0)-Number(a.relevanceScore||0)||String(a.title||"").localeCompare(String(b.title||""));});});
  candidate.categories=["LISTEN","WATCH","READ"].map(function(category){return groups[category];}).filter(function(group){return group&&(group.items||[]).length;});return candidate;
}

function eePutReviewedQualityRepair_(post,payload) {
  var previous=eeGetPayload_(post.id),sheet=eePayloadSheet_(),stored=eeEncodePayloadCell_(payload),values=sheet.getDataRange().getValues(),target=values.length+1;
  for(var row=1;row<values.length;row+=1)if(String(values[row][0])===String(post.id)){target=row+1;break;}
  sheet.getRange(target,1,1,8).setValues([[String(post.id),post.url||"",new Date().toISOString(),payload.storefront||EE_APPLE_CONFIG.storefront,stored,"READY","QUALITY_REPAIR",0]]);CacheService.getScriptCache().remove("ee-apple-payload:"+String(post.id));eeClearPublicPayloadCache_(post.id,previous,payload);return true;
}

function eeRepairContaminatedReadyPayloads(dryRun) {
  if(dryRun!==false)return eeAuditContaminatedReadyPayloads();var audit=eeAuditContaminatedReadyPayloads(),registry=eeArtistRegistry_(),sheet=eePayloadSheet_(),values=sheet.getDataRange().getValues(),existingById={},repaired=[];
  for(var row=1;row<values.length;row+=1){if(String(values[row][5])!=="READY")continue;try{existingById[String(values[row][0])]=eeDecodePayloadCell_(String(values[row][4]||""));}catch(error){}}
  audit.findings.forEach(function(finding){if(finding.classification!=="CONTAMINATED"||!finding.automaticRepairSafe)return;var existing=existingById[finding.postId];if(!existing)return;
    try{var post=eeFetchPostById_(finding.postId),candidate=eeGeneratePayload_(post);candidate=eeMergeValidatedRepairItems_(candidate,existing,registry);if(!eePayloadHasRecommendations_(candidate))return;if(eeReadyQualityIssues_(candidate,registry).length)return;eePutReviewedQualityRepair_(post,candidate);repaired.push(finding.postId);}catch(error){console.log(JSON.stringify({qualityRepairPostId:finding.postId,status:"PRESERVED_READY",error:String(error&&error.code||error&&error.message||error)}));}
  });
  var result={status:"OK",dryRun:false,counts:audit.counts,findings:audit.findings,repaired:repaired};console.log(JSON.stringify(result));return result;
}

function eeLiteralArtistKey_(value) {
  return String(value||"")
    .trim()
    .replace(/\s+/g," ")
    .toLowerCase();
}

function eeDirectArtistContextRequired_(artist,artistResults) {
  var subjectName=String((artist||{}).canonicalName||""),
      subjectLiteral=eeLiteralArtistKey_(subjectName),
      subjectNorm=eeNorm_(subjectName),
      literalIds={},
      normalizedIds={};

  (artistResults||[]).forEach(function(raw){
    var id=String(raw.artistId||""),
        name=String(raw.artistName||"");

    if(!id)return;

    if(eeLiteralArtistKey_(name)===subjectLiteral)
      literalIds[id]=true;

    if(eeNorm_(name)===subjectNorm)
      normalizedIds[id]=true;
  });

  var literalCount=Object.keys(literalIds).length,
      normalizedCount=Object.keys(normalizedIds).length,
      words=subjectNorm.split(" ").filter(Boolean),
      punctuationDistinct=
        literalCount===1 &&
        normalizedCount>1 &&
        /[?!.$&+]/.test(subjectName);

  if(punctuationDistinct)return false;

  return normalizedCount>1 || words.length===1;
}

function eeCountryQualifierKeys_(country) {
  var code=String(country||"").toUpperCase(),
      aliases={
        GB:["gb","uk","u k","united kingdom","great britain","british"],
        US:["us","u s","usa","united states","american"],
        FR:["fr","france","french"],
        DE:["de","germany","german"],
        IT:["it","italy","italian"],
        ES:["es","spain","spanish"],
        CA:["ca","canada","canadian"],
        AU:["au","australia","australian"],
        IE:["ie","ireland","irish"],
        NL:["nl","netherlands","dutch"],
        BE:["be","belgium","belgian"],
        SE:["se","sweden","swedish"],
        NO:["no","norway","norwegian"],
        FI:["fi","finland","finnish"],
        DK:["dk","denmark","danish"],
        JP:["jp","japan","japanese"]
      };

  return eeUnique_(
    [code.toLowerCase()].concat(aliases[code]||[])
  ).map(eeNorm_);
}

function eeQualifiedArtistName_(artistName,subjectName) {
  var raw=String(artistName||"").trim(),
      match=raw.match(/^(.*?)\s*[\(\[]([^()\[\]]+)[\)\]]\s*$/);

  if(!match)return null;

  var base=String(match[1]||"").trim(),
      qualifier=String(match[2]||"").trim();

  if(eeNorm_(base)!==eeNorm_(subjectName))return null;

  return {
    base:base,
    qualifier:qualifier,
    normalizedQualifier:eeNorm_(qualifier)
  };
}

function eeContextActivityYear_(profile,key) {
  var span=(profile||{}).lifeSpan||{},
      value=String(span[key]||""),
      match=value.match(/^(\d{4})/);

  return match?Number(match[1]):0;
}

function eeContextualAppleArtistCandidate_(
  subjectName,
  artistResults,
  contextProfile,
  storefront,
  rejected
) {
  if(!contextProfile)return null;

  var subjectNorm=eeNorm_(subjectName),
      countryKeys=eeCountryQualifierKeys_(
        contextProfile.country||""
      ),
      beginYear=eeContextActivityYear_(
        contextProfile,
        "begin"
      ),
      endYear=eeContextActivityYear_(
        contextProfile,
        "end"
      ),
      candidates={};

  (artistResults||[]).forEach(function(raw){
    var id=String(raw.artistId||""),
        artistName=String(raw.artistName||""),
        normalized=eeNorm_(artistName),
        qualified=eeQualifiedArtistName_(
          artistName,
          subjectName
        );

    if(!id||rejected[id])return;

    if(normalized!==subjectNorm&&!qualified)return;

    var qualifierMatch=false;

    if(qualified&&countryKeys.length){
      qualifierMatch=
        countryKeys.indexOf(
          qualified.normalizedQualifier
        )!==-1;
    }

    candidates[id]={
      artistId:id,
      artistName:artistName,
      normalizedExact:normalized===subjectNorm,
      qualified:!!qualified,
      qualifier:
        qualified?qualified.qualifier:"",
      qualifierCountryMatch:qualifierMatch,
      ownReleaseCount:0,
      earliestOwnReleaseYear:0,
      latestOwnReleaseYear:0,
      contradiction:false,
      score:0
    };
  });

  var ids=Object.keys(candidates);

  if(!ids.length)return null;

  /*
   * Catalogue depth is identity evidence here, so collect it independently
   * for each candidate. A combined multi-ID lookup shares a single Apple
   * response limit and can make a valid candidate appear artificially sparse.
   */
  var seenCollections={};

  ids.forEach(function(lookupId){
    var lookup=null;

    try{
      lookup=eeAppleLookup_({
        ids:[lookupId],
        entity:"album",
        storefront:storefront
      });
    }catch(error){
      /*
       * Failure to inspect one candidate must not discard evidence already
       * gathered for the remaining candidates.
       */
      return;
    }

    (lookup.results||[]).forEach(function(raw){
      if(String(raw.wrapperType||"")!=="collection")return;

      var candidate=candidates[lookupId],
          rawArtistId=String(
            raw.artistId||
            raw.collectionArtistId||
            ""
          ),
          rawArtistName=eeNorm_(raw.artistName||""),
          own=
            rawArtistId===lookupId ||
            rawArtistName===eeNorm_(candidate.artistName);

      if(!own)return;

      var collectionId=String(raw.collectionId||""),
          collectionKey=
            lookupId+"|"+
            collectionId+"|"+
            eeNorm_(raw.collectionName||"");

      if(seenCollections[collectionKey])return;

      seenCollections[collectionKey]=true;
      candidate.ownReleaseCount+=1;

      var releaseDate=String(raw.releaseDate||""),
          yearMatch=releaseDate.match(/^(\d{4})/),
          releaseYear=yearMatch?Number(yearMatch[1]):0;

      if(releaseYear){
        if(
          !candidate.earliestOwnReleaseYear ||
          releaseYear<candidate.earliestOwnReleaseYear
        ){
          candidate.earliestOwnReleaseYear=releaseYear;
        }

        if(
          !candidate.latestOwnReleaseYear ||
          releaseYear>candidate.latestOwnReleaseYear
        ){
          candidate.latestOwnReleaseYear=releaseYear;
        }
      }
    });
  });

  var ranked=ids.map(function(id){
    var candidate=candidates[id];

    if(candidate.normalizedExact)
      candidate.score+=15;

    if(candidate.qualified)
      candidate.score+=20;

    if(candidate.qualifierCountryMatch)
      candidate.score+=45;

    candidate.score+=Math.min(
      30,
      candidate.ownReleaseCount*3
    );

    if(candidate.ownReleaseCount>=3)
      candidate.score+=15;

    if(
      beginYear &&
      candidate.earliestOwnReleaseYear
    ){
      if(
        candidate.earliestOwnReleaseYear<
          beginYear-5
      ){
        candidate.contradiction=true;
        candidate.score-=80;
      }else if(
        candidate.earliestOwnReleaseYear>=
          beginYear-2
      ){
        candidate.score+=15;
      }
    }

    if(
      endYear &&
      candidate.latestOwnReleaseYear &&
      candidate.latestOwnReleaseYear>
        endYear+3
    ){
      candidate.score-=15;
    }

    if(
      candidate.qualified &&
      countryKeys.length &&
      !candidate.qualifierCountryMatch
    ){
      candidate.score-=60;
    }

    candidate.accepted=
      !candidate.contradiction &&
      candidate.ownReleaseCount>=2 &&
      (
        candidate.normalizedExact ||
        candidate.qualifierCountryMatch
      );

    return candidate;
  }).sort(function(a,b){
    return Number(b.accepted)-Number(a.accepted) ||
      b.score-a.score ||
      b.ownReleaseCount-a.ownReleaseCount ||
      String(a.artistId).localeCompare(
        String(b.artistId)
      );
  });

  var accepted=ranked.filter(function(candidate){
    return candidate.accepted;
  });

  if(!accepted.length)return null;

  var top=accepted[0],
      second=accepted[1]||null,
      clear=
        !second ||
        top.score>=second.score+15 ||
        (
          top.ownReleaseCount>=6 &&
          top.ownReleaseCount>=
            second.ownReleaseCount*2
        );

  if(!clear)return null;

  return {
    level:"HIGH",
    artistId:top.artistId,
    confidenceScore:100,
    decisionReason:
      top.qualifierCountryMatch
        ?"CONTEXTUAL_QUALIFIED_APPLE_ARTIST"
        :"CONTEXTUAL_CATALOGUE_APPLE_ARTIST",
    hardAmbiguity:false,
    contextualCandidate:{
      artistId:top.artistId,
      artistName:top.artistName,
      qualifier:top.qualifier,
      qualifierCountryMatch:
        top.qualifierCountryMatch,
      ownReleaseCount:top.ownReleaseCount,
      earliestOwnReleaseYear:
        top.earliestOwnReleaseYear,
      latestOwnReleaseYear:
        top.latestOwnReleaseYear,
      score:top.score
    }
  };
}

function eeResolveDirectArtistIdentity_(
  artist,
  analysis,
  artistResults,
  contextProfile,
  contextRequired,
  contextError,
  storefront
) {
  var subjectName=String(
        (artist||{}).canonicalName||
        ((analysis.primaryArtists||[])[0])||
        ""
      ),
      subjectLiteral=eeLiteralArtistKey_(subjectName),
      subjectNorm=eeNorm_(subjectName),
      existingId=String(
        (analysis.existingAppleArtistIds||[])[0]||""
      ),
      mappings=eeIdentityMappings_(),
      rejected={},
      approved={},
      byId={};

  mappings.forEach(function(mapping){
    if(eeNorm_(mapping.alias)!==subjectNorm)return;

    var id=String(mapping.artistId||"");
    if(!id)return;

    if(String(mapping.status||"")==="REJECTED")
      rejected[id]=true;
    else
      approved[id]=true;
  });

  (artistResults||[]).forEach(function(raw){
    var id=String(raw.artistId||""),
        name=String(raw.artistName||"");

    if(!id||rejected[id])return;

    byId[id]={
      artistId:id,
      artistName:name,
      literalExact:
        eeLiteralArtistKey_(name)===subjectLiteral,
      normalizedExact:
        eeNorm_(name)===subjectNorm,
      primaryGenreName:
        String(raw.primaryGenreName||"")
    };
  });

  /*
   * Ambiguous/common names must pass contextual validation before an
   * existing stored Apple ID or identity mapping is allowed to win.
   * This lets resolver upgrades correct previously resolved bad IDs.
   */
  if(contextRequired){
    var contextNames=contextProfile
        ?eeUnique_(
          [contextProfile.name]
            .concat(contextProfile.aliases||[])
        )
        :[],
        contextMatches=contextNames.some(function(name){
          return eeNorm_(name)===subjectNorm;
        });

    if(!contextProfile||!contextMatches){
      return {
        level:"MODERATE",
        artistId:null,
        confidenceScore:45,
        decisionReason:contextError
          ?"CONTEXT_RESOLUTION_UNAVAILABLE"
          :"CONTEXT_REQUIRED_FOR_AMBIGUOUS_NAME",
        hardAmbiguity:true
      };
    }

    var sameNameCandidateCount=Number(
          contextProfile.sameNameCandidateCount||1
        ),
        contextualDecision=
          eeContextualAppleArtistCandidate_(
            subjectName,
            artistResults,
            contextProfile,
            storefront,
            rejected
          );

    /*
     * A context profile can contain an Apple ID learned by an older
     * resolver. For same-name identities, freshly score the current Apple
     * candidates before trusting that stored ID. This prevents stale
     * identity mappings from bypassing contextual disambiguation.
     */
    if(contextualDecision)
      return contextualDecision;

    var contextualAppleId=String(
      contextProfile.appleArtistId||""
    );

    if(
      contextualAppleId &&
      byId[contextualAppleId] &&
      sameNameCandidateCount<=1
    ){
      return {
        level:"HIGH",
        artistId:contextualAppleId,
        confidenceScore:100,
        decisionReason:
          "MUSICBRAINZ_LINKED_APPLE_ARTIST_ID",
        hardAmbiguity:false
      };
    }

    if(
      sameNameCandidateCount>1
    ){
      if(!contextProfile.contextDisambiguated){
        return {
          level:"MODERATE",
          artistId:null,
          confidenceScore:50,
          decisionReason:
            "MUSICBRAINZ_SAME_NAME_IDENTITY_AMBIGUOUS",
          hardAmbiguity:true
        };
      }

      return {
        level:"MODERATE",
        artistId:null,
        confidenceScore:60,
        decisionReason:
          "CONTEXTUAL_MUSICBRAINZ_IDENTITY_UNMAPPED_TO_APPLE",
        hardAmbiguity:true
      };
    }

    return {
      level:"MODERATE",
      artistId:null,
      confidenceScore:55,
      decisionReason:
        "CONTEXTUAL_APPLE_IDENTITY_NOT_CONFIRMED",
      hardAmbiguity:true
    };
  }

  /*
   * Distinctive identities can still use previously verified IDs/mappings.
   */


  var mappedIds=Object.keys(approved).filter(function(id){
    return !!byId[id];
  });

  if(mappedIds.length===1){
    return {
      level:"HIGH",
      artistId:mappedIds[0],
      confidenceScore:100,
      decisionReason:"TRUSTED_IDENTITY_MAPPING",
      hardAmbiguity:false
    };
  }

  if(mappedIds.length>1){
    return {
      level:"MODERATE",
      artistId:null,
      confidenceScore:55,
      decisionReason:
        "MULTIPLE_TRUSTED_IDENTITY_MAPPINGS",
      hardAmbiguity:true
    };
  }
  if(Object.keys(approved).length){
    return {
      level:"MODERATE",
      artistId:null,
      confidenceScore:50,
      decisionReason:"APPROVED_IDENTITY_NOT_CONFIRMED",
      hardAmbiguity:true
    };
  }
  if(existingId&&byId[existingId]){
    return {
      level:"HIGH",
      artistId:existingId,
      confidenceScore:100,
      decisionReason:
        "TRUSTED_EXISTING_APPLE_ARTIST_ID",
      hardAmbiguity:false
    };
  }

  var literalIds=Object.keys(byId).filter(function(id){
    return byId[id].literalExact;
  });

  if(literalIds.length===1){
    return {
      level:"HIGH",
      artistId:literalIds[0],
      confidenceScore:95,
      decisionReason:
        "UNIQUE_LITERAL_EXACT_ARTIST",
      hardAmbiguity:false
    };
  }

  if(literalIds.length>1){
    return {
      level:"MODERATE",
      artistId:null,
      confidenceScore:55,
      decisionReason:
        "MULTIPLE_LITERAL_EXACT_ARTISTS",
      hardAmbiguity:true
    };
  }

  var normalizedIds=Object.keys(byId).filter(function(id){
    return byId[id].normalizedExact;
  });

  if(normalizedIds.length===1){
    return {
      level:"HIGH",
      artistId:normalizedIds[0],
      confidenceScore:90,
      decisionReason:
        "UNIQUE_NORMALIZED_EXACT_ARTIST",
      hardAmbiguity:false
    };
  }

  if(normalizedIds.length>1){
    return {
      level:"MODERATE",
      artistId:null,
      confidenceScore:50,
      decisionReason:
        "MULTIPLE_NORMALIZED_EXACT_ARTISTS",
      hardAmbiguity:true
    };
  }

  return {
    level:"LOW",
    artistId:null,
    confidenceScore:0,
    decisionReason:"NO_EXACT_ARTIST_ENTITY",
    hardAmbiguity:false
  };
}

function eeProfileMatchesArtist_(artist,profile) {
  if(!artist||!profile)return false;

  var artistNames=eeUnique_(
        [artist.canonicalName]
          .concat(artist.aliases||[])
          .concat(artist.alternateSpellings||[])
      ).map(eeNorm_),
      profileNames=eeUnique_(
        [profile.name].concat(profile.aliases||[])
      ).map(eeNorm_);

  return profileNames.some(function(name){
    return artistNames.indexOf(name)!==-1;
  });
}

function eeTrustedArtistIdentityRecovery_(
  artist,
  post,
  currentIdentity,
  contextProfile,
  contextError,
  storefront
) {
  if(
    currentIdentity &&
    currentIdentity.level==="HIGH" &&
    currentIdentity.artistId
  ){
    return {
      identity:currentIdentity,
      contextProfile:contextProfile,
      contextError:contextError||""
    };
  }

  var profile=contextProfile||null,
      errorText=contextError||"";

  if(!profile){
    try{
      var candidate=
        eeCachedEntityProfile_(post)||
        eeAcquireEntityProfile_(post);

      if(eeProfileMatchesArtist_(artist,candidate))
        profile=candidate;
    }catch(error){
      if(!errorText)
        errorText=String(error&&error.message||error||"");
    }
  }else if(!eeProfileMatchesArtist_(artist,profile)){
    profile=null;
  }

  var names=eeUnique_(
    [artist.canonicalName]
      .concat(artist.aliases||[])
      .concat(artist.alternateSpellings||[])
      .concat(
        profile
          ?[profile.name].concat(profile.aliases||[])
          :[]
      )
  );

  for(var index=0;index<names.length;index+=1){
    var alias=String(names[index]||"").trim();

    if(
      !alias ||
      eeNorm_(alias)===eeNorm_(artist.canonicalName)
    )continue;

    var aliasArtist={
          canonicalName:alias,
          appleArtistId:artist.appleArtistId||""
        },
        aliasAnalysis={
          primaryArtists:[alias],
          people:[],
          associatedPeople:[],
          existingAppleArtistIds:
            artist.appleArtistId
              ?[String(artist.appleArtistId)]
              :[],
          relationshipGraph:{nodes:[],edges:[]}
        },
        aliasQuery=eePrimaryLookupQuery_(
          aliasAnalysis,
          storefront,
          "LISTEN",
          "musicArtist"
        ),
        aliasResponse=eeAppleSearch_(aliasQuery),
        aliasIdentity=eeResolveDirectArtistIdentity_(
          aliasArtist,
          aliasAnalysis,
          aliasResponse.results||[],
          null,
          false,
          "",
          storefront
        );

    if(
      aliasIdentity.level==="HIGH" &&
      aliasIdentity.artistId
    ){
      aliasIdentity.decisionReason=
        "TRUSTED_ALIAS_APPLE_ARTIST";
      aliasIdentity.identityAlias=alias;

      return {
        identity:aliasIdentity,
        contextProfile:profile,
        contextError:errorText
      };
    }
  }

  return {
    identity:currentIdentity,
    contextProfile:profile,
    contextError:errorText
  };
}

function eeRelationshipRecommendationProvenance_(
  artist,
  post,
  profile,
  storefront
) {
  if(!eeProfileMatchesArtist_(artist,profile))
    return null;

  /*
   * Recommendation relationships are not identity aliases.
   * Collaborators and producers are deliberately excluded here.
   */
  var relatedNames=eeUnique_(
        []
          .concat(profile.relatedArtists||[])
          .concat(profile.sideProjects||[])
          .concat(profile.members||[])
          .concat(profile.formerMembers||[])
      ),
      identityNames=eeUnique_(
        [artist.canonicalName]
          .concat(artist.aliases||[])
          .concat(artist.alternateSpellings||[])
          .concat([profile.name])
          .concat(profile.aliases||[])
      ).map(eeNorm_);

  relatedNames=relatedNames.filter(function(name){
    return identityNames.indexOf(eeNorm_(name))===-1;
  });

  if(!relatedNames.length)return null;

  var hints={
        primaryArtists:[artist.canonicalName],
        articleArtists:[],
        people:[],
        associatedPeople:eeUnique_(
          []
            .concat(profile.members||[])
            .concat(profile.formerMembers||[])
        ),
        collaborators:[],
        producers:[],
        sideProjects:eeUnique_(profile.sideProjects||[]),
        relatedArtists:eeUnique_(profile.relatedArtists||[]),
        existingAppleArtistIds:[]
      },
      analysis={
        postId:String(post.id||""),
        canonicalUrl:String(post.url||""),
        title:String(post.title||""),
        primaryArtists:[artist.canonicalName],
        people:[],
        associatedPeople:hints.associatedPeople,
        existingAppleArtistIds:[],
        relationshipGraph:eeBuildRelationshipGraph_(hints)
      },
      priority={};

  relatedNames.forEach(function(name,index){
    priority[eeNorm_(name)]=index;
  });

  var plan=eeSearchPlan_(analysis,storefront)
    .filter(function(query){
      return (
        String(query.category||"")==="LISTEN" &&
        Object.prototype.hasOwnProperty.call(
          priority,
          eeNorm_(query.term||"")
        )
      );
    })
    .sort(function(a,b){
      var left=priority[eeNorm_(a.term||"")],
          right=priority[eeNorm_(b.term||"")];

      if(left!==right)return left-right;
      if(a.entity==="album"&&b.entity!=="album")return -1;
      if(b.entity==="album"&&a.entity!=="album")return 1;
      return 0;
    });

  var map={},
      acceptedNames={},
      attempted=0;

  for(
    var index=0;
    index<plan.length && attempted<4;
    index+=1
  ){
    var query=plan[index],
        accepted=false;

    attempted+=1;

    try{
      var response=eeAppleSearch_(query);

      (response.results||[]).forEach(function(raw){
        if(
          eeAddCandidateToMap_(
            map,
            raw,
            query,
            analysis
          )
        )accepted=true;
      });
    }catch(error){
      if(eeEnrichmentTransient_(error))throw error;
      continue;
    }

    if(accepted)
      acceptedNames[eeNorm_(query.term||"")]=
        String(query.term||"");
  }

  var items=Object.keys(map).map(function(key){
    return map[key];
  });

  if(!items.length)return null;

  items.sort(function(a,b){
    return Number(b.relevanceScore||0)-
      Number(a.relevanceScore||0)||
      String(a.title||"").localeCompare(
        String(b.title||"")
      );
  });

  return {
    mode:"RELATED_ARTIST",
    names:Object.keys(acceptedNames).map(function(key){
      return acceptedNames[key];
    }),
    categories:[
      {
        category:"LISTEN",
        items:items
      }
    ]
  };
}

function eePrimaryArtistIdentityPayload_(artist,post) {
  var settings=eeAppleSettings_();

  var analysis={
    primaryArtists:[artist.canonicalName],
    people:[],
    associatedPeople:[],
    existingAppleArtistIds:
      artist.appleArtistId
        ?[String(artist.appleArtistId)]
        :[],
    relationshipGraph:{
      nodes:[],
      edges:[]
    }
  };

  var artistQuery=eePrimaryLookupQuery_(
        analysis,
        settings.storefront,
        "LISTEN",
        "musicArtist"
      ),
      artistDiagnostic=
        eeDiscoveryDiagnosticQuery_(artistQuery),
      artistResponse=eeAppleSearch_(artistQuery),
      artistResults=artistResponse.results||[];

  eeDiscoveryDiagnosticCandidates_(
    artistDiagnostic,
    artistResponse
  );

  var contextRequired=
        eeDirectArtistContextRequired_(
          artist,
          artistResults
        ),
      contextProfile=null,
      contextError="";

  if(contextRequired){
    try{
      contextProfile=
        eeCachedEntityProfile_(post)||
        eeAcquireEntityProfile_(post);
    }catch(error){
      contextError=String(
        error&&error.message||error||""
      );
    }
  }

  var directIdentity=
    eeResolveDirectArtistIdentity_(
      artist,
      analysis,
      artistResults,
      contextProfile,
      contextRequired,
      contextError,
      settings.storefront
    );

  if(!(directIdentity.level==="HIGH"&&directIdentity.artistId)){
    var identityRecovery=eeTrustedArtistIdentityRecovery_(
      artist,
      post,
      directIdentity,
      contextProfile,
      contextError,
      settings.storefront
    );

    directIdentity=identityRecovery.identity||directIdentity;
    contextProfile=
      identityRecovery.contextProfile||contextProfile;

    if(!contextError)
      contextError=identityRecovery.contextError||"";
  }

  if(directIdentity.hardAmbiguity){
    eeDiscoveryDiagnosticDecision_(
      artistDiagnostic,
      false,
      directIdentity.decisionReason
    );

    return {
      schemaVersion:1,
      generationVersion:EE_APPLE_CONFIG.generationVersion,
      identity:directIdentity,
      categories:[],
      diagnostics:{
        fastPrimaryIdentity:true,
        hardIdentityAmbiguity:true,
        searchIntents:[
          "LISTEN:musicArtist:"+artist.canonicalName
        ],
        artistRawResultCount:artistResults.length,
        albumRawResultCount:0,
        directIdentityReason:
          directIdentity.decisionReason,
        contextRequired:contextRequired,
        contextMusicBrainzId:
          contextProfile
            ?String(contextProfile.musicBrainzId||"")
            :"",
        contextError:contextError
      }
    };
  }

  eeDiscoveryDiagnosticDecision_(
    artistDiagnostic,
    directIdentity.level==="HIGH",
    directIdentity.decisionReason
  );

  var albumQuery=eePrimaryLookupQuery_(
        analysis,
        settings.storefront,
        "LISTEN",
        "album"
      ),
      albumResults=[],
      map={},
      identity=directIdentity,
      albumSearchPerformed=false;

  /*
   * A unique, verified artist entity is already enough to establish
   * catalogue ownership. Do not perform a second text search merely to
   * rediscover the same identity; use the authoritative artist ID lookup
   * below to populate releases. Only ambiguous/low direct identity needs
   * the album-text fallback.
   */
  if(!(directIdentity.level==="HIGH"&&directIdentity.artistId)){
    var albumDiagnostic=
          eeDiscoveryDiagnosticQuery_(albumQuery),
        albumResponse=eeAppleSearch_(albumQuery);

    albumSearchPerformed=true;
    albumResults=albumResponse.results||[];

    eeDiscoveryDiagnosticCandidates_(
      albumDiagnostic,
      albumResponse
    );

    albumResults.forEach(function(raw){
      if(
        eeAddCandidateToMap_(
          map,
          raw,
          albumQuery,
          analysis
        )
      ){
        eeDiscoveryDiagnosticDecision_(
          albumDiagnostic,
          true,
          "QUALIFYING_RELATIONSHIP"
        );
      }else{
        eeDiscoveryDiagnosticDecision_(
          albumDiagnostic,
          false,
          "NO_QUALIFYING_RELATIONSHIP"
        );
      }
    });

    identity=eeResolveIdentity_(
      analysis,
      albumResults
    );
  }

  var relationshipProvenance=null;

  if(!(identity.level==="HIGH"&&identity.artistId)){
    relationshipProvenance=
      eeRelationshipRecommendationProvenance_(
        artist,
        post,
        contextProfile,
        settings.storefront
      );
  }

  /*
   * A verified Apple artist ID is authoritative for catalogue identity.
   * Fetch releases by that ID so qualified or duplicate display names do
   * not force catalogue discovery back through an ambiguous text search.
   */
  if(identity.level==="HIGH"&&identity.artistId){
    analysis.existingAppleArtistIds=[
      String(identity.artistId)
    ];

    var directAlbumRows=[];

    try{
      var directAlbumResponse=eeAppleLookup_({
        ids:[identity.artistId],
        entity:"album",
        storefront:settings.storefront
      });

      directAlbumRows=(directAlbumResponse.results||[])
        .filter(function(raw){
          return raw.collectionId &&
            String(
              raw.artistId||
              raw.collectionArtistId||
              ""
            )===String(identity.artistId);
        });
    }catch(error){
      if(error&&error.retryable)throw error;
      directAlbumRows=[];
    }

    directAlbumRows.forEach(function(raw){
      eeAddCandidateToMap_(
        map,
        raw,
        albumQuery,
        analysis
      );
    });
  }

  var items=Object.keys(map).map(function(key){
    return map[key];
  });

  if(identity.level==="HIGH"&&identity.artistId){
    items=items.filter(function(item){
      return !item.appleArtistId ||
        String(item.appleArtistId)===
          String(identity.artistId);
    });
  }

  items.sort(function(a,b){
    return Number(b.relevanceScore||0)-
      Number(a.relevanceScore||0)||
      String(a.title||"").localeCompare(
        String(b.title||"")
      );
  });

  return {
    schemaVersion:1,
    generationVersion:EE_APPLE_CONFIG.generationVersion,
    identity:identity,
    categories:relationshipProvenance
      ?relationshipProvenance.categories
      :items.length
        ?[{category:"LISTEN",items:items}]
        :[],
    recommendationProvenance:relationshipProvenance
      ?{
          mode:relationshipProvenance.mode,
          names:relationshipProvenance.names
        }
      :null,
    diagnostics:{
      fastPrimaryIdentity:true,
      hardIdentityAmbiguity:false,
      searchIntents:albumSearchPerformed
        ?[
          "LISTEN:musicArtist:"+artist.canonicalName,
          "LISTEN:album:"+artist.canonicalName
        ]
        :[
          "LISTEN:musicArtist:"+artist.canonicalName
        ],
      artistRawResultCount:artistResults.length,
      albumRawResultCount:albumResults.length,
      directIdentityReason:
        directIdentity.decisionReason,
      contextRequired:contextRequired,
      contextMusicBrainzId:
        contextProfile
          ?String(contextProfile.musicBrainzId||"")
          :"",
      contextError:contextError
    }
  };
}

var EE_APPLE_ENRICHMENT_QUERIES_PER_RUN=3;
function eeEnrichmentQueryKey_(query){return [query.category,query.media,query.entity,eeNorm_(query.term||""),String(query.storefront||"").toUpperCase()].join("|");}
function eeEnrichmentTransient_(error){var value=String((error&&error.code)||(error&&error.message)||error||"");return !!(error&&error.retryable)||/HTTP_(?:403|429|5\d\d)|HEADROOM|COOLDOWN|network|timed?\s*out|connection|service unavailable|fetch failed|Service invoked too many times for one day/i.test(value);}

function eeArtistLockedAnalysis_(artist,post,appleArtistId) {
  artist=artist||{};post=post||{};
  var primary=String(artist.canonicalName||"").trim(),hints={
    primaryArtists:primary?[primary]:[],
    articleArtists:[],
    people:[],
    associatedPeople:eeUnique_([].concat(artist.members||[],artist.formerMembers||[])),
    collaborators:eeUnique_(artist.collaborators||[]),
    producers:eeUnique_(artist.producers||[]),
    sideProjects:eeUnique_(artist.sideProjects||[]),
    relatedArtists:eeUnique_(artist.associatedActs||[]),
    existingAppleArtistIds:eeUnique_([appleArtistId,artist.appleArtistId].filter(Boolean)).map(String)
  };
  return {
    postId:String(post.id||""),canonicalUrl:String(post.url||""),title:String(post.title||""),
    primaryArtists:hints.primaryArtists,people:[],associatedPeople:hints.associatedPeople,
    existingAppleArtistIds:hints.existingAppleArtistIds,relationshipGraph:eeBuildRelationshipGraph_(hints)
  };
}

function eeIncrementalResolvedEnrichment_(artist,post,existing) {
  var analysis=eeArtistLockedAnalysis_(artist,post,existing.appleArtistId),settings=eeAppleSettings_(),plan=eeSearchPlan_(analysis,settings.storefront);
  var prior=(existing.catalogue||{}).enrichment||{},completed={},map={};
  (prior.completedQueries||[]).forEach(function(key){completed[String(key)]=true;});
  ((existing.catalogue||{}).categories||[]).forEach(function(group){(group.items||[]).forEach(function(item){map[String(item.category||group.category)+":"+String(item.stableId||item.url||item.title)]=item;});});
  var attempted=0,lastError="";
  for(var index=0;index<plan.length&&attempted<EE_APPLE_ENRICHMENT_QUERIES_PER_RUN;index+=1){
    var query=plan[index],key=eeEnrichmentQueryKey_(query);if(completed[key])continue;
    var queryDiagnostic=eeDiscoveryDiagnosticQuery_(query);
    try{
      var response=eeAppleSearch_(query);eeDiscoveryDiagnosticCandidates_(queryDiagnostic,response);
      (response.results||[]).forEach(function(raw){if(eeAddCandidateToMap_(map,raw,query,analysis))eeDiscoveryDiagnosticDecision_(queryDiagnostic,true,"QUALIFYING_RELATIONSHIP");else eeDiscoveryDiagnosticDecision_(queryDiagnostic,false,"NO_QUALIFYING_RELATIONSHIP");});
      completed[key]=true;attempted+=1;
    }catch(error){if(!eeEnrichmentTransient_(error))throw error;lastError=String(error.code||error.message||error);break;}
  }
  var completedKeys=Object.keys(completed),remaining=plan.filter(function(query){return !completed[eeEnrichmentQueryKey_(query)];}),groups={LISTEN:[],WATCH:[],READ:[]};
  Object.keys(map).forEach(function(key){var item=map[key];if(groups[item.category])groups[item.category].push(item);});
  var categories=[];["LISTEN","WATCH","READ"].forEach(function(category){groups[category].sort(function(a,b){return eePrimaryRecommendationRank_(a,[artist.canonicalName],[existing.appleArtistId])-eePrimaryRecommendationRank_(b,[artist.canonicalName],[existing.appleArtistId])||Number(b.relevanceScore||0)-Number(a.relevanceScore||0)||String(a.title||"").localeCompare(String(b.title||""));});if(groups[category].length)categories.push({category:category,items:groups[category]});});
  var state={status:remaining.length?"PENDING":"FINALIZE",completedQueries:completedKeys,totalQueries:plan.length,pendingQueries:remaining.length,lastError:lastError};
  eeDiscoveryDiagnosticEnrichment_(state);
  return {readyForFinalization:!remaining.length&&!lastError,categories:categories,enrichment:state,lastError:lastError};
}

function eeDiscoverArtistCatalogue_(artist,post,forceRefresh,revalidateIdentity) {
  var diagnostic=eeDiscoveryDiagnosticStart_(artist);
  var lease="CATALOGUE_"+String(artist.slug||"").replace(/[^A-Za-z0-9_-]/g,"_");
  if(!eeAcquireWorkerLease_(lease,360000)){var busy=new Error("ARTIST_DISCOVERY_BUSY");busy.code="ARTIST_DISCOVERY_BUSY";busy.retryable=true;eeDiscoveryDiagnosticFinish_(diagnostic,"RETRY_LATER",busy.code,busy);throw busy;}
  try{
    var existing=eeGetArtistCatalogue_(artist.slug);if(existing&&existing.appleArtistId&&existing.status!=="RESOLVED"){existing.status="RESOLVED";existing.identityConfidence="HIGH";}
    if(existing&&existing.status!=="DEFERRED"&&!eeArtistNeedsIdentityResolution_(existing)&&!revalidateIdentity&&!forceRefresh){eeDiscoveryDiagnosticFinish_(diagnostic,existing.status,"EXISTING_CATALOGUE",null);return existing;}
    if(forceRefresh&&existing&&existing.status==="RESOLVED"&&existing.appleArtistId&&!eeArtistHasConflictingApprovedId_(existing)){
      var progress=eeIncrementalResolvedEnrichment_(artist,post,existing);
      if(!progress.readyForFinalization){
        var pendingRecord={artistKey:artist.slug,canonicalName:artist.canonicalName,appleArtistId:existing.appleArtistId,musicBrainzId:existing.musicBrainzId||artist.musicBrainzId||"",identityConfidence:existing.identityConfidence||"HIGH",status:"RESOLVED",error:progress.lastError,categories:progress.categories,representativePostId:String(post.id),staleAfter:new Date().toISOString(),enrichment:progress.enrichment};
        eePutArtistCatalogue_(pendingRecord);pendingRecord.catalogue={schemaVersion:1,generationVersion:EE_APPLE_CONFIG.generationVersion,artistKey:pendingRecord.artistKey,canonicalName:pendingRecord.canonicalName,categories:pendingRecord.categories,enrichment:pendingRecord.enrichment};eeDiscoveryDiagnosticFinish_(diagnostic,"RESOLVED","ENRICHMENT_PENDING",progress.lastError?{code:progress.lastError}:null);return pendingRecord;
      }
    }
    if(forceRefresh&&existing&&existing.status==="RESOLVED"&&existing.appleArtistId&&!eeArtistHasConflictingApprovedId_(existing)&&progress&&progress.readyForFinalization){
      var finalizedEnrichment=progress.enrichment||{};
      finalizedEnrichment.status="COMPLETE";finalizedEnrichment.lastError="";
      var finalized={artistKey:artist.slug,canonicalName:artist.canonicalName,appleArtistId:existing.appleArtistId,musicBrainzId:existing.musicBrainzId||artist.musicBrainzId||"",identityConfidence:existing.identityConfidence||"HIGH",status:"RESOLVED",error:"",categories:progress.categories||[],representativePostId:String(post.id),staleAfter:"",enrichment:finalizedEnrichment};
      eePutArtistCatalogue_(finalized);finalized.catalogue={schemaVersion:1,generationVersion:EE_APPLE_CONFIG.generationVersion,artistKey:finalized.artistKey,canonicalName:finalized.canonicalName,categories:finalized.categories,enrichment:finalized.enrichment};eeDiscoveryDiagnosticEnrichment_(finalizedEnrichment);eeDiscoveryDiagnosticFinish_(diagnostic,"RESOLVED","TARGET_LOCKED_ENRICHMENT_COMPLETE",null);return finalized;
    }
    var legacy=eePrimaryArtistIdentityPayload_(artist,post),fastResolved=String((legacy.identity||{}).level)==="HIGH"&&!!(legacy.identity||{}).artistId,fastHardAmbiguity=!!((legacy.diagnostics||{}).hardIdentityAmbiguity);
    var identity=legacy.identity||{},provenanceOnly=!!legacy.recommendationProvenance;
    var categories=(legacy.categories||[]).map(function(group){return {category:group.category,items:(group.items||[]).filter(function(item){return provenanceOnly||group.category!=="LISTEN"||!item.creator||(identity.artistId&&item.appleArtistId&&String(item.appleArtistId)===String(identity.artistId))||eeNorm_(item.creator)===eeNorm_(artist.canonicalName);})};}).filter(function(group){return group.items.length;});
    var confidence=String(identity.level||"LOW"),appleArtistId=identity.artistId||artist.appleArtistId||"",status=appleArtistId?"RESOLVED":provenanceOnly&&categories.length?"RELATED":confidence==="HIGH"?"DEFERRED":confidence==="MODERATE"?"AMBIGUOUS":"ERROR",errorReason=status==="DEFERRED"?"APPLE_ARTIST_ID_UNRESOLVED":status==="ERROR"?"APPLE_ARTIST_DISCOVERY_EXHAUSTED":"";
    if(status==="ERROR"&&!provenanceOnly)categories=[];
    var enrichment=status==="RESOLVED"?{status:fastResolved?"PENDING":"FULL",completedQueries:[],totalQueries:0,pendingQueries:fastResolved?1:0,lastError:""}:null;
    var retryAfter=status==="DEFERRED"?new Date(Date.now()+(eeArtistClearCanonical_(artist)?EE_APPLE_CLEAR_IDENTITY_RETRY_MS:EE_APPLE_ARTIST_DEFERRED_RETRY_MS)).toISOString():"";
    var record={artistKey:artist.slug,canonicalName:artist.canonicalName,appleArtistId:appleArtistId,musicBrainzId:artist.musicBrainzId||"",identityConfidence:confidence,status:status,error:errorReason,categories:categories,representativePostId:String(post.id),staleAfter:fastResolved?new Date().toISOString():"",retryAfter:retryAfter,enrichment:enrichment,recommendationProvenance:provenanceOnly?legacy.recommendationProvenance:null};
    eePutArtistCatalogue_(record);var properties=PropertiesService.getScriptProperties();properties.setProperty("EE_APPLE_CATALOGUE_GENERATION_COUNT",String(Number(properties.getProperty("EE_APPLE_CATALOGUE_GENERATION_COUNT")||0)+1));record.catalogue={schemaVersion:1,generationVersion:EE_APPLE_CONFIG.generationVersion,artistKey:record.artistKey,canonicalName:record.canonicalName,categories:record.categories};if(enrichment)record.catalogue.enrichment=enrichment;if(record.recommendationProvenance)record.catalogue.recommendationProvenance=record.recommendationProvenance;eeDiscoveryDiagnosticEnrichment_(enrichment);eeDiscoveryDiagnosticFinish_(diagnostic,status,errorReason||(fastResolved?"PRIMARY_IDENTITY_CONFIDENT":status==="RESOLVED"?"CONFIDENT_MATCH":status==="RELATED"?"RELATIONSHIP_PROVENANCE":"PLAUSIBLE_MATCH"),null);return record;
  }catch(error){
    if(forceRefresh&&existing&&existing.status==="RESOLVED"&&existing.appleArtistId&&!eeArtistHasConflictingApprovedId_(existing)&&eeEnrichmentTransient_(error)){
      var transientReason=String(error.code||error.message||error),preservedCategories=(progress&&progress.categories)||((existing.catalogue||{}).categories||[]),preservedState=(progress&&progress.enrichment)||(existing.catalogue||{}).enrichment||{};
      preservedState={status:"FINALIZE_PENDING",completedQueries:preservedState.completedQueries||[],totalQueries:Number(preservedState.totalQueries||0),pendingQueries:Number(preservedState.pendingQueries||0),lastError:transientReason};eeDiscoveryDiagnosticEnrichment_(preservedState);
      var preserved={artistKey:artist.slug,canonicalName:artist.canonicalName,appleArtistId:existing.appleArtistId,musicBrainzId:existing.musicBrainzId||artist.musicBrainzId||"",identityConfidence:existing.identityConfidence||"HIGH",status:"RESOLVED",error:transientReason,categories:preservedCategories,representativePostId:String(post.id),staleAfter:new Date().toISOString(),enrichment:preservedState};
      eePutArtistCatalogue_(preserved);preserved.catalogue={schemaVersion:1,generationVersion:EE_APPLE_CONFIG.generationVersion,artistKey:preserved.artistKey,canonicalName:preserved.canonicalName,categories:preserved.categories,enrichment:preserved.enrichment};eeDiscoveryDiagnosticFinish_(diagnostic,"RESOLVED","ENRICHMENT_PENDING",error);return preserved;
    }
    eeDiscoveryDiagnosticFinish_(diagnostic,error&&error.retryable?"RETRY_LATER":"ERROR",String((error&&error.code)||(error&&error.message)||"DISCOVERY_ERROR"),error);throw error;
  }finally{eeReleaseWorkerLease_(lease);}
}


function eeNextStaleArtistIdentityRetryCandidate_() {
  var sheet=eeReadOnlySheet_("Apple Artists"),values=sheet.getDataRange().getValues();
  for(var row=1;row<values.length;row+=1){
    var status=String(values[row][7]||""),
        resolverVersion=Math.max(0,Number(values[row][16]||0));
    if((status==="ERROR"||status==="AMBIGUOUS"||status==="RELATED")&&
       resolverVersion<EE_APPLE_IDENTITY_RESOLVER_VERSION){
      return {
        row:row+1,
        artistKey:String(values[row][0]||""),
        canonicalName:String(values[row][1]||""),
        representativePostId:String(values[row][11]||""),
        previousStatus:status,
        previousResolverVersion:resolverVersion,
        error:String(values[row][12]||"")
      };
    }
  }
  return null;
}

function eePreviewNextStaleArtistIdentityRetry() {
  var candidate=eeNextStaleArtistIdentityRetryCandidate_();
  var result=candidate?{
    status:"ELIGIBLE",
    resolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION,
    candidate:candidate
  }:{
    status:"NONE",
    resolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION
  };
  console.log(JSON.stringify(result));
  return result;
}

function eeRetryNextStaleArtistIdentity() {
  if(!eeAcquireWorkerLease_("MANUAL_IDENTITY_RETRY",240000))return {status:"BUSY"};
  var candidate=null;
  try{
    eeSetExecutionDeadline_(Date.now()+240000);
    candidate=eeNextStaleArtistIdentityRetryCandidate_();
    if(!candidate){
      var none={status:"NONE",resolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION};
      console.log(JSON.stringify(none));
      return none;
    }
    /* Ensure the new resolver-version column exists before the write. */
    eeArtistCatalogueSheet_();

    var registry=eeArtistRegistry_(),
        artist=registry.artists.filter(function(value){
          return value.slug===candidate.artistKey;
        })[0]||{
          slug:candidate.artistKey,
          canonicalName:candidate.canonicalName,
          aliases:[],
          ambiguityClass:"provisional"
        },
        post=eeFetchArtistRepresentativePost_(artist,candidate.representativePostId),
        catalogue=eeDiscoverArtistCatalogue_(artist,post),
        result={
          status:"RETRIED",
          row:candidate.row,
          artistKey:candidate.artistKey,
          canonicalName:candidate.canonicalName,
          previousStatus:candidate.previousStatus,
          previousResolverVersion:candidate.previousResolverVersion,
          newStatus:String((catalogue||{}).status||""),
          newResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION,
          appleArtistId:String((catalogue||{}).appleArtistId||""),
          identityConfidence:String((catalogue||{}).identityConfidence||""),
          categoryCounts:((catalogue||{}).categories||[]).map(function(group){
            return [String(group.category||""),(group.items||[]).length];
          }),
          error:String((catalogue||{}).error||"")
        };

    if(result.newStatus==="RESOLVED")
      PropertiesService.getScriptProperties().setProperty("EE_APPLE_ASSEMBLY_INDEX","1");

    console.log(JSON.stringify(result));
    return result;
  }catch(error){
    var failed={
      status:"FAILED",
      candidate:candidate,
      error:String(error&&error.code||error&&error.message||error)
    };
    console.log(JSON.stringify(failed));
    return failed;
  }finally{
    eeClearExecutionDeadline_();
    eeReleaseWorkerLease_("MANUAL_IDENTITY_RETRY");
  }
}

function eeDiscoverArtistCatalogueReadOnly_(artist,post) {
  var legacy=eePrimaryArtistIdentityPayload_(artist,post),
      fastResolved=String((legacy.identity||{}).level)==="HIGH"&&!!(legacy.identity||{}).artistId,
      fastHardAmbiguity=!!((legacy.diagnostics||{}).hardIdentityAmbiguity);

  var identity=legacy.identity||{},
      categories=(legacy.categories||[]).map(function(group){
        return {
          category:group.category,
          items:(group.items||[]).filter(function(item){
            return group.category!=="LISTEN"||
              !item.creator||
              (identity.artistId&&item.appleArtistId&&String(item.appleArtistId)===String(identity.artistId))||
              eeNorm_(item.creator)===eeNorm_(artist.canonicalName);
          })
        };
      }).filter(function(group){
        return group.items.length;
      }),
      confidence=String(identity.level||"LOW"),
      appleArtistId=identity.artistId||artist.appleArtistId||"",
      status=appleArtistId
        ?"RESOLVED"
        :confidence==="HIGH"
          ?"UNRESOLVED"
          :confidence==="MODERATE"
          ?"AMBIGUOUS"
          :"ERROR",
      record={
        artistKey:artist.slug,
        canonicalName:artist.canonicalName,
        appleArtistId:appleArtistId,
        musicBrainzId:artist.musicBrainzId||"",
        identityConfidence:confidence,
        status:status,
        error:status==="UNRESOLVED"?"APPLE_ARTIST_ID_UNRESOLVED":status==="ERROR"?"APPLE_ARTIST_DISCOVERY_EXHAUSTED":"",
        categories:status==="ERROR"?[]:categories,
        representativePostId:String(post.id)
      };

  record.catalogue={
    schemaVersion:1,
    generationVersion:EE_APPLE_CONFIG.generationVersion,
    artistKey:record.artistKey,
    canonicalName:record.canonicalName,
    categories:record.categories
  };

  return record;
}


    function eeArchiveRepairEligibility_(evidence) {
      evidence=evidence||{};

      var taxonomy=String(evidence.taxonomy||""),
          reasons=[],
          ordinary=taxonomy==="ORDINARY_SINGLE_SUBJECT",
          subject=String(evidence.authoritativeSubject||""),
          subjectKey=String(evidence.authoritativeArtistKey||""),
          catalogueKey=String(evidence.catalogueArtistKey||""),
          catalogueName=String(evidence.catalogueArtistName||""),
          catalogueId=String(evidence.catalogueAppleArtistId||""),
          payloadId=String(evidence.payloadAppleArtistId||""),
          confidence=String(evidence.identityConfidence||"");

      if(
        !ordinary||
        evidence.bloggerExists===false||
        !subject||
        !subjectKey||
        confidence!=="HIGH"
      ){
        return {
          tier:"D",
          reasons:["DEFERRED_NON_ORDINARY_OR_AMBIGUOUS"],
          preserveValidatedContent:false
        };
      }

      [
        ["wrongPrimary","WRONG_PRIMARY"],
        ["catalogueOwnerMismatch","CATALOGUE_OWNER_MISMATCH"],
        ["contextPromotedAsArtist","CONTEXT_PROMOTED_AS_ARTIST"],
        ["charliContamination","CHARLI_CONTAMINATION"],
        ["suspiciousSharedAppleId","SUSPICIOUS_SHARED_APPLE_ID"],
        ["unprovenHistoricalRecovery","UNPROVEN_HISTORICAL_RECOVERY"]
      ].forEach(function(rule){
        if(evidence[rule[0]])reasons.push(rule[1]);
      });

      if(reasons.length){
        return {
          tier:"A",
          reasons:reasons,
          preserveValidatedContent:!!evidence.existingContentValid
        };
      }

      if(
        !evidence.cataloguePresent||
        !evidence.catalogueResolved||
        !catalogueKey||
        !catalogueName||
        !catalogueId
      ){
        return {
          tier:"C",
          reasons:["CATALOGUE_UNRESOLVED"],
          preserveValidatedContent:!!evidence.existingContentValid
        };
      }

      if(
        eeNorm_(subject)!==eeNorm_(catalogueName)||
        subjectKey!==catalogueKey||
        !payloadId||
        payloadId!==catalogueId||
        evidence.catalogueValid!==true||
        evidence.exactSubjectEvidence!==true
      ){
        return {
          tier:"A",
          reasons:["INDEPENDENT_IDENTITY_EVIDENCE_INCOMPLETE_OR_CONFLICTING"],
          preserveValidatedContent:!!evidence.existingContentValid
        };
      }

      return {
        tier:"B",
        reasons:["INDEPENDENT_HEALTHY_LEGACY_IDENTITY"],
        preserveValidatedContent:!!evidence.existingContentValid
      };
    }

    function eeHistoricalArtistCatalogueRecovery_(artist) {
      var values=eePayloadSheet_().getDataRange().getValues(),
          needle=eeNorm_((artist||{}).canonicalName||""),
          ids={},
          best=null;

      if(!needle)return null;

      for(var row=1;row<values.length;row+=1){
        if(String(values[row][5]||"")!=="READY")continue;

        var payload={};

        try{
          payload=eeDecodePayloadCell_(values[row][4]);
        }catch(error){
          continue;
        }

        if(!eePayloadHasRecommendations_(payload))continue;

        var names=((payload.subject||{}).primaryArtists||[]),
            identity=payload.identity||{},
            id=String(identity.artistId||"");

        if(
          names.length!==1||
          eeNorm_(names[0])!==needle||
          String(identity.level||"")!=="HIGH"||
          !id
        )continue;

        var exactEvidence=false;

        (payload.categories||[]).forEach(function(group){
          (group.items||[]).forEach(function(item){
            var itemId=String(
                  (item||{}).appleArtistId||
                  (item||{}).collectionArtistId||
                  ""
                ),
                creator=eeNorm_((item||{}).creator||"");

            if(
              (itemId&&itemId===id)||
              (creator&&creator===needle)
            ){
              exactEvidence=true;
            }
          });
        });

        if(!exactEvidence)continue;

        ids[id]=true;

        if(Object.keys(ids).length>1)return null;

        best={
          appleArtistId:id,
          categories:[],
          representativePostId:String(payload.postId||"")
        };
      }

      return Object.keys(ids).length===1?best:null;
    }

function eeGeneratePayload_(post) {
  var registry=eeArtistRegistry_(),
      analysis=eeFastArticleIdentity_(post,registry),
      directMultiPrimary=
        eeDirectMultiPrimaryArticle_(post,analysis);
  eePutArticleIdentity_(analysis);

  if(!analysis.primaryArtistKeys.length)
    return eeAssemblePayloadFromCatalogues_(post,analysis,[]);

  var catalogues=[];

  analysis.primaryArtistKeys.forEach(function(key,index){
    var artist=registry.artists.filter(function(value){
          return value.slug===key;
        })[0]||{
          canonicalName:analysis.primaryArtists[index],
          slug:key,
          aliases:[],
          ambiguityClass:"provisional"
        },
        record=eeGetArtistCatalogue_(key);

    if(!String((record||{}).appleArtistId||"")){
      var historical=eeHistoricalArtistCatalogueRecovery_(artist);

      if(historical){
        record={
          artistKey:artist.slug,
          canonicalName:artist.canonicalName,
          appleArtistId:historical.appleArtistId,
          musicBrainzId:String((record||{}).musicBrainzId||artist.musicBrainzId||""),
          identityConfidence:"HIGH",
          status:"RESOLVED",
          error:"",
          categories:historical.categories,
          representativePostId:String(post.id),
          transientRetryCount:0,
          lastTransientError:"",
          retryAfter:"",
          identityResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION
        };

        record.catalogue={
          schemaVersion:1,
          generationVersion:EE_APPLE_CONFIG.generationVersion,
          artistKey:record.artistKey,
          canonicalName:record.canonicalName,
          categories:record.categories
        };

        if(!(typeof EE_APPLE_READ_ONLY_GENERATION!=="undefined"&&EE_APPLE_READ_ONLY_GENERATION))
          eePutArtistCatalogue_(record);
      }
    }

    var needsResolution=eeArtistNeedsIdentityResolution_(record),
        needsRevalidation=eeArtistNeedsResolverRevalidation_(record),
        needsCatalogueRecovery=!!(
          record &&
          record.status==="RESOLVED" &&
          !eePayloadHasRecommendations_(record.catalogue)
        );

    /*
     * Ordinary article generation reuses a valid resolved catalogue.
     * Resolver-version upgrades belong to the maintenance worker so a
     * healthy READY article does not synchronously rediscover its artist.
     */
    if(
      (needsResolution||needsCatalogueRecovery) &&
      (
        !catalogues.length||
        directMultiPrimary
      )
    ){
      if(typeof EE_APPLE_READ_ONLY_GENERATION!=="undefined"&&EE_APPLE_READ_ONLY_GENERATION)
        record=eeDiscoverArtistCatalogueReadOnly_(artist,post);
      else
        record=eeDiscoverArtistCatalogue_(
          artist,
          post,
          false,
          needsRevalidation||needsCatalogueRecovery
        );
    }

    if(
      record &&
      record.status==="RESOLVED" &&
      eePayloadHasRecommendations_(record.catalogue)
    )catalogues.push(record);
  });

  return eeAssemblePayloadFromCatalogues_(post,analysis,catalogues);
}

function eeAnalyzeArchiveWorker() {
  if(!eeAcquireWorkerLease_("IDENTITY",240000))return {status:"BUSY"};
  try{
    var properties=PropertiesService.getScriptProperties(),
        resolverVersion=String(EE_APPLE_IDENTITY_RESOLVER_VERSION);

    // A resolver change must re-analyse existing articles, not merely new ones.
    if(properties.getProperty("EE_APPLE_ARTICLE_IDENTITY_RESOLVER_VERSION")!==resolverVersion){
      properties.setProperty("EE_APPLE_ARTICLE_IDENTITY_RESOLVER_VERSION",resolverVersion);
      properties.setProperty("EE_APPLE_IDENTITY_INDEX","1");
      properties.setProperty("EE_APPLE_ASSEMBLY_INDEX","1");
      properties.deleteProperty("EE_APPLE_IDENTITY_COMPLETE");
    }

    var cursor=Math.max(1,Number(properties.getProperty("EE_APPLE_IDENTITY_INDEX")||1)),
        posts=eeFetchPosts_(cursor,100),
        registry=eeArtistRegistry_(),
        artistRows=eeArtistCatalogueSheet_().getDataRange().getValues(),
        knownArtistKeys={};for(var knownRow=1;knownRow<artistRows.length;knownRow+=1)knownArtistKeys[String(artistRows[knownRow][0])]=true;
  posts.forEach(function(post){var analysis=eeFastArticleIdentity_(post,registry);eePutArticleIdentity_(analysis,registry,knownArtistKeys);});
  if(posts.length)properties.setProperty("EE_APPLE_IDENTITY_INDEX",String(cursor+posts.length));else properties.setProperty("EE_APPLE_IDENTITY_COMPLETE","true");
  var result={status:posts.length?"OK":"COMPLETE",startIndex:cursor,analyzed:posts.length,nextIndex:cursor+posts.length};console.log(JSON.stringify(result));return result;}finally{eeReleaseWorkerLease_("IDENTITY");}
}


var EE_APPLE_PRODUCTION_MAX_ATTEMPTS_PER_RUN=4;
var EE_APPLE_PRODUCTION_TIME_LIMIT_MS=180000;
var EE_APPLE_PRODUCTION_POST_HEADROOM_MS=30000;
var EE_APPLE_PRODUCTION_NEWEST_SCAN=12;

function eeProductionCanStartPost_(deadline) {return Date.now()+EE_APPLE_PRODUCTION_POST_HEADROOM_MS<deadline;}
function eeAppleExecutionHeadroom_(error){return String((error&&error.code)||(error&&error.message)||error||"")==="APPLE_SEARCH_EXECUTION_HEADROOM";}

function eeStoredPayloadGeneration_(stored) {try{return Number((eeDecodePayloadCell_(stored)||{}).generationVersion||0);}catch(error){return 0;}}

function eeProductionPayloadState_() {
  var values=eePayloadSheet_().getDataRange().getValues(),selected={},map={};
  for(var row=1;row<values.length;row+=1){
    var postId=String(values[row][0]||"");if(!postId)continue;
    var candidate=eePayloadRowRecord_(values[row],row+1);
    if(eePayloadRowPreferred_(candidate,selected[postId]))selected[postId]=candidate;
  }
  Object.keys(selected).forEach(function(postId){var record=selected[postId],stored=record.row[4];map[postId]={status:record.status,generationVersion:eeStoredPayloadGeneration_(stored),hasRecommendations:record.validReady,error:String(record.row[6]||""),retryCount:Math.max(0,Number(record.row[7]||0))};});
  return map;
}

function eeProductionNeedsPost_(state) {
  if(!state)return true;if(state.status==="READY"&&state.hasRecommendations)return false;if(state.status==="EMPTY"&&state.generationVersion>=EE_APPLE_CONFIG.generationVersion)return false;
  if(state.status==="ERROR"&&eeEnrichmentTransient_(state.error||""))return true;
  if(state.status==="ERROR"&&state.generationVersion>=EE_APPLE_CONFIG.generationVersion&&state.retryCount>=2)return false;
  return true;
}

function eeProductionMaintenanceStep_(properties,deadline) {
  var phases=["DISCOVERY","ENRICHMENT","ASSEMBLY"],index=Math.max(0,Number(properties.getProperty("EE_APPLE_PRODUCTION_MAINTENANCE_PHASE")||0))%phases.length,phase=phases[index],result;
  if(Date.now()>=deadline-15000)return {phase:phase,status:"HEADROOM"};
  eeSetExecutionDeadline_(deadline);
  if(phase==="DISCOVERY")result=eeDiscoverArtistsMaintenanceWorker_();
  else if(phase==="ENRICHMENT")result=eeRefreshStaleArtistsMaintenanceWorker_();
  else result=eeAssembleArticlePayloadsMaintenanceWorker_();
  var resultStatus=String((result||{}).status||"");
  if(resultStatus!=="QUOTA_EXHAUSTED"&&resultStatus!=="HEADROOM"){
    properties.setProperty(
      "EE_APPLE_PRODUCTION_MAINTENANCE_PHASE",
      String((index+1)%phases.length)
    );
  }
  return {
    phase:phase,
    status:resultStatus,
    result:result||null
  };
}

function eeAppleRecommendationsProductionWorker() {
  if(!eeAppleSettings_().enabled)return {status:"DISABLED"};
  var properties=PropertiesService.getScriptProperties(),cooldownUntil=Number(properties.getProperty("EE_APPLE_COOLDOWN_UNTIL")||0);
  if(cooldownUntil>Date.now()){var cooling={status:"COOLDOWN",generationVersion:EE_APPLE_CONFIG.generationVersion,attempted:0,ready:0,empty:0,error:0,retryLater:0,retryAfter:new Date(cooldownUntil).toISOString(),elapsedMs:0};console.log(JSON.stringify(cooling));return cooling;}
  if(!eeAcquireWorkerLease_("PRODUCTION",240000))return {status:"BUSY"};
  var started=Date.now(),deadline=started+EE_APPLE_PRODUCTION_TIME_LIMIT_MS,generation=String(EE_APPLE_CONFIG.generationVersion),state=eeProductionPayloadState_(),attemptedThisRun={},stopRequested=false;
  var totals={status:"OK",generationVersion:EE_APPLE_CONFIG.generationVersion,attempted:0,ready:0,empty:0,error:0,retryLater:0,skippedReady:0,newestAttempted:0,archiveAttempted:0,nextCursor:1,maintenance:null,elapsedMs:0};
  if(properties.getProperty("EE_APPLE_PRODUCTION_GENERATION")!==generation){properties.setProperty("EE_APPLE_PRODUCTION_GENERATION",generation);properties.setProperty("EE_APPLE_PRODUCTION_INDEX","1");}
  eeSetExecutionDeadline_(deadline);
  try{
    function processPost(post,source){
      if(!post||totals.attempted>=EE_APPLE_PRODUCTION_MAX_ATTEMPTS_PER_RUN||!eeProductionCanStartPost_(deadline))return false;var postId=String(post.id),prior=state[postId]||null;if(attemptedThisRun[postId])return false;
      if(!eeProductionNeedsPost_(prior)){if(prior&&prior.status==="READY")totals.skippedReady+=1;return false;}
      attemptedThisRun[postId]=true;totals.attempted+=1;if(source==="NEWEST")totals.newestAttempted+=1;else totals.archiveAttempted+=1;
      try{var payload=eeProcessPost_(post,prior?prior.retryCount+1:0),ready=eePayloadHasRecommendations_(payload);if(ready)totals.ready+=1;else totals.empty+=1;state[postId]={status:ready?"READY":"EMPTY",generationVersion:EE_APPLE_CONFIG.generationVersion,hasRecommendations:ready,retryCount:prior?prior.retryCount+1:0};}
      catch(error){if(eeAppleDailyQuotaCooldown_(error)){totals.retryLater+=1;totals.status="QUOTA_EXHAUSTED";stopRequested=true;if(source==="ARCHIVE"){properties.setProperty("EE_APPLE_PRODUCTION_INDEX",String(Math.max(1,cursor-1)));}return false;}if(error&&(error.retryable||eeEnrichmentTransient_(error))){totals.retryLater+=1;totals.status="RETRY_LATER";stopRequested=true;if(source==="ARCHIVE"){properties.setProperty("EE_APPLE_PRODUCTION_INDEX",String(Math.max(1,cursor-1)));}return false;}totals.error+=1;state[postId]={status:"ERROR",generationVersion:EE_APPLE_CONFIG.generationVersion,hasRecommendations:false,error:String(error&&error.message||error),retryCount:prior?prior.retryCount+1:1};}
      return true;
    }
    var newest=eeFetchPosts_(1,EE_APPLE_PRODUCTION_NEWEST_SCAN);
    for(var index=0;index<newest.length&&!stopRequested&&totals.attempted<EE_APPLE_PRODUCTION_MAX_ATTEMPTS_PER_RUN&&eeProductionCanStartPost_(deadline);index+=1)if(!attemptedThisRun[String(newest[index].id)]&&eeProductionNeedsPost_(state[String(newest[index].id)]||null))processPost(newest[index],"NEWEST");
    var cursor=Math.max(1,Number(properties.getProperty("EE_APPLE_PRODUCTION_INDEX")||1));
    while(!stopRequested&&totals.attempted<EE_APPLE_PRODUCTION_MAX_ATTEMPTS_PER_RUN&&eeProductionCanStartPost_(deadline)){var posts=eeFetchPosts_(cursor,25);if(!posts.length){cursor=1;properties.setProperty("EE_APPLE_PRODUCTION_INDEX","1");break;}var found=false;for(var row=0;row<posts.length&&!stopRequested&&totals.attempted<EE_APPLE_PRODUCTION_MAX_ATTEMPTS_PER_RUN&&eeProductionCanStartPost_(deadline);row+=1){var post=posts[row];cursor+=1;properties.setProperty("EE_APPLE_PRODUCTION_INDEX",String(cursor));if(attemptedThisRun[String(post.id)]||!eeProductionNeedsPost_(state[String(post.id)]||null)){if((state[String(post.id)]||{}).status==="READY")totals.skippedReady+=1;continue;}found=true;processPost(post,"ARCHIVE");break;}if(found)continue;if(posts.length<25){cursor=1;properties.setProperty("EE_APPLE_PRODUCTION_INDEX","1");break;}}
    if(!stopRequested){
      totals.maintenance=eeProductionMaintenanceStep_(properties,deadline);
      var maintenanceResult=(totals.maintenance||{}).result||{};
      if((totals.maintenance||{}).status==="HEADROOM"){totals.status="TIME_LIMIT";}
      if(maintenanceResult.status==="QUOTA_EXHAUSTED"){
        totals.status="QUOTA_EXHAUSTED";
        totals.retryLater+=1;
        totals.retryAfter=new Date(Number(
          properties.getProperty("EE_APPLE_COOLDOWN_UNTIL")
        )).toISOString();
      }
    }
    totals.nextCursor=Math.max(1,Number(properties.getProperty("EE_APPLE_PRODUCTION_INDEX")||1));totals.elapsedMs=Date.now()-started;if(Date.now()>=deadline&&totals.status==="OK")totals.status="TIME_LIMIT";console.log(JSON.stringify(totals));return totals;
  }catch(error){
    if(eeAppleExecutionHeadroom_(error)){
      totals.status="TIME_LIMIT";
      totals.nextCursor=Math.max(1,Number(properties.getProperty("EE_APPLE_PRODUCTION_INDEX")||1));
      totals.elapsedMs=Date.now()-started;
      console.log(JSON.stringify(totals));
      return totals;
    }
    if(eeAppleDailyQuotaCooldown_(error)){
      totals.status="QUOTA_EXHAUSTED";
      totals.retryLater+=1;
      totals.nextCursor=Math.max(1,Number(
        properties.getProperty("EE_APPLE_PRODUCTION_INDEX")||1
      ));
      totals.retryAfter=new Date(Number(
        properties.getProperty("EE_APPLE_COOLDOWN_UNTIL")
      )).toISOString();
      totals.elapsedMs=Date.now()-started;
      console.log(JSON.stringify(totals));
      return totals;
    }
    throw error;
  }finally{eeClearExecutionDeadline_();eeReleaseWorkerLease_("PRODUCTION");}
}

/* Single installed production trigger. */
function eeDiscoverArtistsWorker() {return eeAppleRecommendationsProductionWorker();}

function eeRunArtistDiscoveryMaintenanceOnce() {
  return eeDiscoverArtistsMaintenanceWorker_();
}


function eeDiscoverArtistsMaintenanceWorker_() {
  if(!eeAcquireWorkerLease_("DISCOVERY",240000))return {status:"BUSY"};
  try{
    var sheet=eeArtistCatalogueSheet_(),values=sheet.getDataRange().getValues(),properties=PropertiesService.getScriptProperties();
    var resolverVersion=String(EE_APPLE_IDENTITY_RESOLVER_VERSION);
    if(properties.getProperty("EE_APPLE_ARTIST_DISCOVERY_RESOLVER_VERSION")!==resolverVersion){
      properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_RESOLVER_VERSION",resolverVersion);
      if(String(properties.getProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX")||"1")!=="1")properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX","1");
    }
    var cursor=Math.max(1,Number(properties.getProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX")||1));
    eeSetExecutionDeadline_(Math.min(EE_APPLE_EXECUTION_DEADLINE||Date.now()+180000,Date.now()+180000));
    for(var row=cursor;row<values.length&&Date.now()<EE_APPLE_EXECUTION_DEADLINE;row+=1){
      var rowStatus=String(values[row][7]||""),rowResolverVersion=Math.max(0,Number(values[row][16]||0));
      var rowNeedsIdentity=rowStatus==="UNRESOLVED"||((rowStatus==="ERROR"||rowStatus==="AMBIGUOUS"||rowStatus==="RELATED")&&rowResolverVersion<EE_APPLE_IDENTITY_RESOLVER_VERSION);
      if(!rowNeedsIdentity){
        properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX",String(row+1));
        continue;
      }
      var artistKey=String(values[row][0]),canonicalName=String(values[row][1]),representativePostId=String(values[row][11]||"");
      properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX",String(row));
      try{
        var registry=eeArtistRegistry_(),artist=registry.artists.filter(function(value){return value.slug===artistKey;})[0]||{slug:artistKey,canonicalName:canonicalName,aliases:[],ambiguityClass:"provisional"},post=eeFetchArtistRepresentativePost_(artist,representativePostId);
        var catalogue=eeDiscoverArtistCatalogue_(artist,post,false,false);
        if(!catalogue||["RESOLVED","RELATED","AMBIGUOUS","DEFERRED","ERROR"].indexOf(String(catalogue.status))===-1)throw new Error("ARTIST_DISCOVERY_NO_TERMINAL_STATUS");
        properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX",String(row+1));
        if(catalogue.status==="ERROR")console.log(JSON.stringify({artistKey:artistKey,canonicalName:canonicalName,terminalStatus:"ERROR",errorReason:catalogue.error||"APPLE_ARTIST_DISCOVERY_EXHAUSTED",nextCursor:row+1}));
      }catch(error){
        if(eeAppleExecutionHeadroom_(error)){
          properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX",String(row));
          return {status:"HEADROOM",artistKey:artistKey,cursor:row};
        }
        if(eeAppleDailyQuotaCooldown_(error)){
          properties.setProperty(
            "EE_APPLE_ARTIST_DISCOVERY_INDEX",String(row)
          );
          return {
            status:"QUOTA_EXHAUSTED",
            artistKey:artistKey,
            cursor:row
          };
        }
        if(eeEnrichmentTransient_(error)){
          var transientError=String(error.code||error.message||error),retryCount=Math.max(0,Number(values[row][13]||0))+1,retryAfter="";
          if(retryCount<EE_APPLE_ARTIST_TRANSIENT_RETRY_LIMIT){
            eePutArtistCatalogue_({artistKey:artistKey,canonicalName:canonicalName,identityConfidence:"UNRESOLVED",status:"UNRESOLVED",representativePostId:representativePostId,error:transientError,categories:[],transientRetryCount:retryCount,lastTransientError:transientError});
            properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX",String(row));
            console.log(JSON.stringify({artistKey:artistKey,canonicalName:canonicalName,transientError:transientError,retryCount:retryCount,retryLimit:EE_APPLE_ARTIST_TRANSIENT_RETRY_LIMIT,cursor:row}));
            return {status:"RETRY_LATER",artistKey:artistKey,error:transientError,retryCount:retryCount,retryLimit:EE_APPLE_ARTIST_TRANSIENT_RETRY_LIMIT};
          }
          if(eeArtistClearCanonical_(artist)){
            retryAfter=new Date(Date.now()+EE_APPLE_CLEAR_IDENTITY_RETRY_MS).toISOString();
            eePutArtistCatalogue_({artistKey:artistKey,canonicalName:canonicalName,identityConfidence:"UNRESOLVED",status:"UNRESOLVED",representativePostId:representativePostId,error:transientError,categories:[],transientRetryCount:retryCount,lastTransientError:transientError,retryAfter:retryAfter});
            properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX",String(row+1));
            console.log(JSON.stringify({artistKey:artistKey,canonicalName:canonicalName,terminalStatus:"IDENTITY_RETRY_PENDING",lastTransientError:transientError,retryCount:retryCount,retryAfter:retryAfter,nextCursor:row+1}));
            continue;
          }
          retryAfter=new Date(Date.now()+EE_APPLE_ARTIST_DEFERRED_RETRY_MS).toISOString();
          eePutArtistCatalogue_({artistKey:artistKey,canonicalName:canonicalName,identityConfidence:"DEFERRED",status:"DEFERRED",representativePostId:representativePostId,error:transientError,categories:[],transientRetryCount:retryCount,lastTransientError:transientError,retryAfter:retryAfter});
          properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX",String(row+1));
          console.log(JSON.stringify({artistKey:artistKey,canonicalName:canonicalName,terminalStatus:"DEFERRED",lastTransientError:transientError,retryCount:retryCount,retryAfter:retryAfter,nextCursor:row+1}));
          continue;
        }
        var errorReason=String(error.code||error.message||error);
        eePutArtistCatalogue_({artistKey:artistKey,canonicalName:canonicalName,identityConfidence:"ERROR",status:"ERROR",representativePostId:representativePostId,error:errorReason,categories:[]});
        properties.setProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX",String(row+1));
        console.log(JSON.stringify({artistKey:artistKey,canonicalName:canonicalName,terminalStatus:"ERROR",errorReason:errorReason,nextCursor:row+1}));
      }
    }
    return {status:"OK",cursor:Number(properties.getProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX")||1)};
  }finally{eeClearExecutionDeadline_();eeReleaseWorkerLease_("DISCOVERY");}
}

function eeRefreshStaleArtistsMaintenanceWorker_() {
  if(!eeAcquireWorkerLease_("STALE_REFRESH",240000))return {status:"BUSY"};
  try{var sheet=eeArtistCatalogueSheet_(),values=sheet.getDataRange().getValues(),properties=PropertiesService.getScriptProperties(),cursor=Math.max(1,Number(properties.getProperty("EE_APPLE_STALE_REFRESH_INDEX")||1));eeSetExecutionDeadline_(Math.min(EE_APPLE_EXECUTION_DEADLINE||Date.now()+180000,Date.now()+180000));
  for(var row=cursor;row<values.length;row+=1){
    var status=String(values[row][7]||""),appleArtistId=String(values[row][4]||""),isVerifiedResolved=!!appleArtistId&&(status==="RESOLVED"||status==="DEFERRED"||String(values[row][6]||"")==="HIGH"),isDeferred=status==="DEFERRED"&&!isVerifiedResolved,storedCatalogue={};try{storedCatalogue=values[row][8]?eeDecodePayloadCell_(String(values[row][8])):{};}catch(decodeError){}var enrichmentStatus=String(((storedCatalogue.enrichment||{}).status)||""),isEnrichmentPending=isVerifiedResolved&&enrichmentStatus!=="FULL",isStale=isVerifiedResolved&&(isEnrichmentPending||(values[row][10]&&Date.parse(String(values[row][10]))<=Date.now())),retryAfter=String(values[row][15]||"");
    var artistKey=String(values[row][0]),canonicalName=String(values[row][1]),representativePostId=String(values[row][11]||""),registry=eeArtistRegistry_(),artist=registry.artists.filter(function(value){return value.slug===artistKey;})[0]||{slug:artistKey,canonicalName:canonicalName,aliases:[],ambiguityClass:"provisional"};
    var isClearIdentityRetry=status==="UNRESOLVED"&&eeArtistClearCanonical_(artist)&&!!retryAfter&&Date.parse(retryAfter)<=Date.now();
    if(!isStale&&!isClearIdentityRetry&&(!isDeferred||!retryAfter||Date.parse(retryAfter)>Date.now())){properties.setProperty("EE_APPLE_STALE_REFRESH_INDEX",String(row+1));continue;}
    try{
      var post=eeFetchArtistRepresentativePost_(artist,representativePostId),catalogue=eeDiscoverArtistCatalogue_(artist,post,isVerifiedResolved);
      properties.setProperty("EE_APPLE_STALE_REFRESH_INDEX",String(row+1));
      return {status:isVerifiedResolved?"ENRICHMENT_REFRESHED":isDeferred?"DEFERRED_RETRIED":"IDENTITY_RETRIED",artistKey:artist.slug,terminalStatus:String(catalogue&&catalogue.status||""),cursor:row+1};
    }catch(error){
      if(eeAppleExecutionHeadroom_(error)){
        properties.setProperty("EE_APPLE_STALE_REFRESH_INDEX",String(row));
        return {status:"HEADROOM",artistKey:artistKey,cursor:row};
      }
      if(eeAppleDailyQuotaCooldown_(error)){
        properties.setProperty(
          "EE_APPLE_STALE_REFRESH_INDEX",String(row)
        );
        return {
          status:"QUOTA_EXHAUSTED",
          artistKey:artistKey,
          cursor:row
        };
      }
      var errorReason=String(error&&error.code||error&&error.message||error);
      if(eeEnrichmentTransient_(error)){
        if(isVerifiedResolved){
          var priorCatalogue={};try{priorCatalogue=values[row][8]?eeDecodePayloadCell_(values[row][8]):{};}catch(decodeError){}var priorEnrichment=priorCatalogue.enrichment||{status:"PENDING",completedQueries:[],totalQueries:0,pendingQueries:1};priorEnrichment.status="PENDING";priorEnrichment.lastError=errorReason;
          eePutArtistCatalogue_({artistKey:artistKey,canonicalName:canonicalName,appleArtistId:appleArtistId,musicBrainzId:String(values[row][5]||""),identityConfidence:"HIGH",status:"RESOLVED",representativePostId:representativePostId,error:errorReason,categories:priorCatalogue.categories||[],staleAfter:new Date().toISOString(),enrichment:priorEnrichment,lastTransientError:errorReason});
          properties.setProperty("EE_APPLE_STALE_REFRESH_INDEX",String(row+1));return {status:"ENRICHMENT_PENDING",artistKey:artist.slug,error:errorReason,terminalStatus:"RESOLVED",cursor:row+1};
        }
        var retryCount=Math.max(0,Number(values[row][13]||0))+1,nextRetryAfter=new Date(Date.now()+EE_APPLE_ARTIST_DEFERRED_RETRY_MS).toISOString();
        if(eeArtistClearCanonical_(artist)){nextRetryAfter=new Date(Date.now()+EE_APPLE_CLEAR_IDENTITY_RETRY_MS).toISOString();eePutArtistCatalogue_({artistKey:artistKey,canonicalName:canonicalName,identityConfidence:"UNRESOLVED",status:"UNRESOLVED",representativePostId:representativePostId,error:errorReason,categories:[],transientRetryCount:retryCount,lastTransientError:errorReason,retryAfter:nextRetryAfter});properties.setProperty("EE_APPLE_STALE_REFRESH_INDEX",String(row+1));return {status:"IDENTITY_RETRY_PENDING",artistKey:artist.slug,error:errorReason,retryCount:retryCount,retryAfter:nextRetryAfter,cursor:row+1};}
        eePutArtistCatalogue_({artistKey:artistKey,canonicalName:canonicalName,identityConfidence:"DEFERRED",status:"DEFERRED",representativePostId:representativePostId,error:errorReason,categories:[],transientRetryCount:retryCount,lastTransientError:errorReason,retryAfter:nextRetryAfter});
        properties.setProperty("EE_APPLE_STALE_REFRESH_INDEX",String(row+1));
        console.log(JSON.stringify({artistKey:artistKey,canonicalName:canonicalName,terminalStatus:"DEFERRED",lastTransientError:errorReason,retryCount:retryCount,retryAfter:nextRetryAfter,nextCursor:row+1}));
        return {status:"DEFERRED",artistKey:artist.slug,error:errorReason,retryCount:retryCount,retryAfter:nextRetryAfter,cursor:row+1};
      }
      eePutArtistCatalogue_({artistKey:artistKey,canonicalName:canonicalName,identityConfidence:"ERROR",status:"ERROR",representativePostId:representativePostId,error:errorReason,categories:[]});
      properties.setProperty("EE_APPLE_STALE_REFRESH_INDEX",String(row+1));
      return {status:"ERROR",artistKey:artist.slug,error:errorReason,cursor:row+1};
    }
  }
  properties.setProperty("EE_APPLE_STALE_REFRESH_INDEX","1");return {status:"COMPLETE",cursor:1};}finally{eeClearExecutionDeadline_();eeReleaseWorkerLease_("STALE_REFRESH");}
}

function eeAssemblyIdentityRows_(values) {
  // A user can sort the entire sheet, moving its header into the data area.
  // Identify records by Blogger post ID, not physical row position.
  var byId={},headers=0,malformed=0,duplicates=0;
  for(var i=0;i<values.length;i+=1) {
    var record=values[i],postId=String(record[0]||"").trim();
    if(postId==="postId" && String(record[4]||"")==="primaryArtistKeys"){headers+=1;continue;}
    if(!postId)continue;
    if(!/^\d+$/.test(postId)){malformed+=1;console.log(JSON.stringify({kind:"APPLE_IDENTITY_INVALID_ID",sheetRow:i+1}));continue;}
    try {
      var keys=JSON.parse(String(record[4]||"[]")),names=JSON.parse(String(record[5]||"[]"));
      if(!Array.isArray(keys)||!Array.isArray(names)||
          !keys.every(function(k){return typeof k==="string";})||
          !names.every(function(n){return typeof n==="string";}))throw new Error("Invalid artist arrays");
    }catch(error){
      malformed+=1;
      console.log(JSON.stringify({kind:"APPLE_IDENTITY_INVALID_JSON",postId:postId,sheetRow:i+1}));
      continue;
    }
    var previous=byId[postId];
    if(previous)duplicates+=1;
    if(!previous||String(record[2]||"")>=String(previous.values[2]||""))
      byId[postId]={postId:postId,values:record};
  }
  var rows=Object.keys(byId).sort().map(function(id){return byId[id];});
  if(headers||malformed||duplicates)
    console.log(JSON.stringify({kind:"APPLE_IDENTITY_SHEET_AUDIT",headerRows:headers,malformedRows:malformed,duplicatePostIds:duplicates,validPosts:rows.length}));
  return rows;
}

function eeAssemblyResumeIndex_(rows,lastPostId) {
  if(!lastPostId)return 0;
  for(var i=0;i<rows.length;i+=1)if(rows[i].postId>lastPostId)return i;
  return rows.length;
}

function eeAdvanceAssemblyCursor_(properties,postId,nextCursor) {
  properties.setProperty("EE_APPLE_ASSEMBLY_AFTER_POST_ID",postId);
  properties.setProperty("EE_APPLE_ASSEMBLY_INDEX",String(nextCursor));
}

var EE_APPLE_ASSEMBLY_ROW_LIMIT=25;
var EE_APPLE_ASSEMBLY_TIME_LIMIT_MS=150000;
function eeAssembleArticlePayloadsMaintenanceWorker_() {
  if(!eeAcquireWorkerLease_("ASSEMBLY",240000))return {status:"BUSY"};
  var started=Date.now();
  try{
    var properties=PropertiesService.getScriptProperties(),sheet=eeArticleIdentitySheet_(),values=sheet.getDataRange().getValues(),identityRows=eeAssemblyIdentityRows_(values),cursor=eeAssemblyResumeIndex_(identityRows,String(properties.getProperty("EE_APPLE_ASSEMBLY_AFTER_POST_ID")||""));
    var totals={status:"OK",processed:0,readyWritten:0,readyPreserved:0,skippedNoSubject:0,skippedUnresolved:0,skippedNoProducts:0,skippedMissingPost:0,nextCursor:cursor,elapsedMs:0};
    for(var row=cursor;row<identityRows.length&&totals.processed<EE_APPLE_ASSEMBLY_ROW_LIMIT&&Date.now()-started<EE_APPLE_ASSEMBLY_TIME_LIMIT_MS;row+=1){
      var nextCursor=row+1,identityRow=identityRows[row].values,postId=identityRows[row].postId;totals.processed+=1;
      var keys=JSON.parse(String(identityRow[4]||"[]"));if(!keys.length){totals.skippedNoSubject+=1;eeAdvanceAssemblyCursor_(properties,postId,nextCursor);totals.nextCursor=nextCursor;continue;}
      var records=keys.map(eeGetArtistCatalogue_).filter(Boolean),resolved=records.filter(function(record){return record.status==="RESOLVED"||record.status==="RELATED";});if(!resolved.length){totals.skippedUnresolved+=1;eeAdvanceAssemblyCursor_(properties,postId,nextCursor);totals.nextCursor=nextCursor;continue;}
      var catalogues=resolved.filter(function(record){return eePayloadHasRecommendations_(record.catalogue);});if(!catalogues.length){totals.skippedNoProducts+=1;eeAdvanceAssemblyCursor_(properties,postId,nextCursor);totals.nextCursor=nextCursor;continue;}
      var postId=String(identityRow[0]),post=null;
      try{
        post=eeFetchPostById_(postId);
      }catch(error){
        if(String(error&&error.message||error)==="Blogger post not found: "+postId){
          totals.skippedMissingPost+=1;
          eeAdvanceAssemblyCursor_(properties,postId,nextCursor);
          totals.nextCursor=nextCursor;
          continue;
        }
        throw error;
      }
      var analysis={primaryArtistKeys:keys,primaryArtists:JSON.parse(String(identityRow[5]||"[]")),people:[],identityConfidence:String(identityRow[6]),articleType:String(identityRow[9])},payload=eeAssemblePayloadFromCatalogues_(post,analysis,catalogues);if(!eePayloadHasRecommendations_(payload)){totals.skippedNoProducts+=1;eeAdvanceAssemblyCursor_(properties,postId,nextCursor);totals.nextCursor=nextCursor;continue;}
      var existing=eeGetPayload_(String(identityRow[0])),preserved=eePayloadHasRecommendations_(existing)&&!eePayloadAtLeastAsUseful_(payload,existing);eePutPayload_(post,payload,"READY","",0);if(preserved)totals.readyPreserved+=1;else totals.readyWritten+=1;
      eeAdvanceAssemblyCursor_(properties,postId,nextCursor);totals.nextCursor=nextCursor;
    }
    if(eeAssemblyResumeIndex_(identityRows,String(properties.getProperty("EE_APPLE_ASSEMBLY_AFTER_POST_ID")||""))>=identityRows.length){properties.deleteProperty("EE_APPLE_ASSEMBLY_AFTER_POST_ID");properties.setProperty("EE_APPLE_ASSEMBLY_INDEX","1");}
    totals.nextCursor=Math.max(1,Number(properties.getProperty("EE_APPLE_ASSEMBLY_INDEX")||1));
    totals.elapsedMs=Date.now()-started;console.log(JSON.stringify(totals));return totals;
  }finally{eeReleaseWorkerLease_("ASSEMBLY");}
}


/* Old scheduled entry points remain intentionally idle: the single production
   worker rotates through their internal maintenance implementations. */
function eeRefreshStaleArtistsWorker() {return {status:"LEGACY_TRIGGER_IDLE",productionTrigger:"eeDiscoverArtistsWorker"};}
function eeAssembleArticlePayloadsWorker() {return {status:"LEGACY_TRIGGER_IDLE",productionTrigger:"eeDiscoverArtistsWorker"};}


function eeSeedArtistCataloguesFromGeneration2() {
  var values=eePayloadSheet_().getDataRange().getValues(),registry=eeArtistRegistry_(),seeded=0;
  for(var row=1;row<values.length;row+=1){if(String(values[row][5])!=="READY")continue;var payload=eeDecodePayloadCell_(values[row][4]);if(!eePayloadHasRecommendations_(payload)||Number(payload.generationVersion)!==2)continue;var names=((payload.subject||{}).primaryArtists||[]);if(names.length!==1)continue;var artist=registry.artists.filter(function(value){return eeNorm_(value.canonicalName)===eeNorm_(names[0]);})[0];if(!artist||eeGetArtistCatalogue_(artist.slug))continue;var identity=payload.identity||{};if(identity.level!=="HIGH")continue;eePutArtistCatalogue_({artistKey:artist.slug,canonicalName:artist.canonicalName,appleArtistId:identity.artistId||"",identityConfidence:"HIGH",status:"RESOLVED",categories:payload.categories,representativePostId:String(payload.postId)});seeded+=1;}
  return {status:"OK",seeded:seeded};
}

function eeArchitectureStatus() {
  var properties=PropertiesService.getScriptProperties(),identity=eeArticleIdentitySheet_().getDataRange().getValues(),artists=eeArtistCatalogueSheet_().getDataRange().getValues(),payloads=eePayloadSheet_().getDataRange().getValues(),result={postsAnalyzed:Math.max(0,identity.length-1),canonicalArtists:Math.max(0,artists.length-1),verifiedAppleIds:0,unresolvedArtists:0,ambiguousArtists:0,deferredArtists:0,resolvedFullyEnriched:0,resolvedEnrichmentPending:0,partiallyEnrichedArtists:0,articlesWaitingOnEnrichment:0,artistTransientRetries:0,staleArtists:0,payloadStatus:{READY:0,EMPTY:{},ERROR:{}},staleIdentityRetriesPending:0,appleCalls:Number(properties.getProperty("EE_APPLE_CALL_COUNT")||0),appleCacheHits:Number(properties.getProperty("EE_APPLE_CACHE_HIT_COUNT")||0),catalogueGenerations:Number(properties.getProperty("EE_APPLE_CATALOGUE_GENERATION_COUNT")||0),identityCursor:Number(properties.getProperty("EE_APPLE_IDENTITY_INDEX")||1),artistDiscoveryCursor:Number(properties.getProperty("EE_APPLE_ARTIST_DISCOVERY_INDEX")||1),assemblyCursor:Number(properties.getProperty("EE_APPLE_ASSEMBLY_INDEX")||1),staleRefreshCursor:Number(properties.getProperty("EE_APPLE_STALE_REFRESH_INDEX")||1),cooldownUntil:properties.getProperty("EE_APPLE_COOLDOWN_UNTIL")||null,mostRecentTransientFailure:properties.getProperty("EE_APPLE_LAST_TRANSIENT_FAILURE")||null},pendingArtistKeys={};
  for(var row=1;row<artists.length;row+=1){var rowStatus=String(artists[row][7]||""),rowAppleId=String(artists[row][4]||""),rowStale=!!artists[row][10]&&Date.parse(String(artists[row][10]))<=Date.now(),verifiedResolved=!!rowAppleId&&(rowStatus==="RESOLVED"||rowStatus==="DEFERRED"||String(artists[row][6]||"")==="HIGH");if(rowAppleId)result.verifiedAppleIds+=1;if(rowStatus==="UNRESOLVED")result.unresolvedArtists+=1;if(rowStatus==="AMBIGUOUS")result.ambiguousArtists+=1;if((rowStatus==="ERROR"||rowStatus==="AMBIGUOUS"||rowStatus==="RELATED")&&Math.max(0,Number(artists[row][16]||0))<EE_APPLE_IDENTITY_RESOLVER_VERSION)result.staleIdentityRetriesPending+=1;if(rowStatus==="DEFERRED"&&!verifiedResolved)result.deferredArtists+=1;if(verifiedResolved){var catalogue={};try{catalogue=artists[row][8]?eeDecodePayloadCell_(artists[row][8]):{};}catch(error){}var enrichment=(catalogue.enrichment||{}).status||"";if(enrichment==="FULL")result.resolvedFullyEnriched+=1;else{result.resolvedEnrichmentPending+=1;pendingArtistKeys[String(artists[row][0])]=true;if((catalogue.categories||[]).some(function(group){return (group.items||[]).length;}))result.partiallyEnrichedArtists+=1;}}result.artistTransientRetries+=Math.max(0,Number(artists[row][13]||0));if(rowStale)result.staleArtists+=1;}
  var readyPayloadPosts={};for(var payloadRow=1;payloadRow<payloads.length;payloadRow+=1){if(String(payloads[payloadRow][5]||"")==="READY"&&eeStoredPayloadHasRecommendations_(payloads[payloadRow][4]))readyPayloadPosts[String(payloads[payloadRow][0])]=true;}
  for(var identityRow=1;identityRow<identity.length;identityRow+=1){var identityKeys=[];try{identityKeys=JSON.parse(String(identity[identityRow][4]||"[]"));}catch(error){}if(!readyPayloadPosts[String(identity[identityRow][0])]&&identityKeys.some(function(key){return pendingArtistKeys[String(key)];}))result.articlesWaitingOnEnrichment+=1;}
  for(var index=1;index<payloads.length;index+=1){var status=String(payloads[index][5]||""),error=String(payloads[index][6]||"")||"UNCLASSIFIED";if(status==="READY")result.payloadStatus.READY+=1;else if(status==="EMPTY")result.payloadStatus.EMPTY[error]=(result.payloadStatus.EMPTY[error]||0)+1;else if(status==="ERROR")result.payloadStatus.ERROR[error]=(result.payloadStatus.ERROR[error]||0)+1;}
  console.log(JSON.stringify(result));return result;
}



function doGet(event) {
  var params=(event&&event.parameter)||{},callback=String(params.callback||""),postId=String(params.postId||"");
  var output={schemaVersion:1,postId:postId,categories:[]};
  if(params.action==="payload"&&postId&&eeApplePostAllowed_(postId)){
    var category=String(params.category||"").toUpperCase(),parsedOffset=Number(params.offset),parsedLimit=Number(params.limit);
    var offset=Number.isFinite(parsedOffset)&&parsedOffset>=0?Math.floor(parsedOffset):0;
    var limit=Number.isFinite(parsedLimit)&&parsedLimit>0?Math.min(4,Math.floor(parsedLimit)):4;
    var cacheKey="ee-public-v3:"+[postId,category||"ALL",String(offset),String(limit)].join(":");
    var cache=CacheService.getScriptCache(),cached=null;try{cached=cache.get(cacheKey);}catch(cacheReadError){}
    if(cached){
      try{
        var cachedOutput=JSON.parse(cached);
        if(eePayloadHasRecommendations_(cachedOutput))output=cachedOutput;
        else cached=null;
      }catch(cacheParseError){cached=null;}
    }
    if(!cached){
      var page=eePublicPayloadPage_(eeGetPayload_(postId),category,offset,limit);
      if(page){
        output=page;
        var text=JSON.stringify(output);
        if(text.length<90000)try{cache.put(cacheKey,text,EE_APPLE_CONFIG.payloadCacheSeconds);}catch(cacheWriteError){}
      }
    }
  }

  /*
   * Background static-export feed.
   * This is consumed by GitHub Actions, never by article visitors.
   * It exports stored READY cells in bounded row batches.
   */
  if(params.action==="payload-export"){
    var exportSheet=eeReadOnlySheet_("Apple Payloads"),
        exportLastRow=exportSheet.getLastRow(),
        parsedStart=Number(params.startRow),
        parsedExportLimit=Number(params.limit),
        exportStart=
          Number.isFinite(parsedStart)&&parsedStart>=2
            ?Math.floor(parsedStart)
            :2,
        exportLimit=
          Number.isFinite(parsedExportLimit)&&parsedExportLimit>0
            ?Math.min(100,Math.floor(parsedExportLimit))
            :100,
        exportCount=
          exportLastRow>=exportStart
            ?Math.min(exportLimit,exportLastRow-exportStart+1)
            :0,
        exportRecords=[];

    if(exportCount>0){
      var exportValues=
        exportSheet
          .getRange(exportStart,1,exportCount,8)
          .getValues();

      exportValues.forEach(function(row,index){
        var postIdValue=String(row[0]||""),
            storedValue=String(row[4]||""),
            statusValue=String(row[5]||"");

        if(
          !/^[0-9]+$/.test(postIdValue) ||
          statusValue!=="READY" ||
          !storedValue
        )return;

        var generatedValue=row[2];

        if(generatedValue instanceof Date){
          generatedValue=generatedValue.toISOString();
        }else{
          generatedValue=String(generatedValue||"");
        }

        exportRecords.push({
          postId:postIdValue,
          rowNumber:exportStart+index,
          generatedAt:generatedValue,
          payloadCell:storedValue
        });
      });
    }

    var exportEnd=
          exportCount>0
            ?exportStart+exportCount-1
            :exportStart-1,
        exportComplete=
          exportEnd>=exportLastRow ||
          exportLastRow<2;

    output={
      schemaVersion:1,
      kind:"APPLE_STATIC_PAYLOAD_EXPORT",
      startRow:exportStart,
      endRow:exportEnd,
      nextRow:exportComplete?0:exportEnd+1,
      complete:exportComplete,
      records:exportRecords
    };
  }

  var body=JSON.stringify(output);
  if(callback&&/^[A-Za-z_$][0-9A-Za-z_$]{0,80}$/.test(callback))return ContentService.createTextOutput(callback+"("+body+");").setMimeType(ContentService.MimeType.JAVASCRIPT);
  return ContentService.createTextOutput(body).setMimeType(ContentService.MimeType.JSON);
}

function eeDiagnoseAppleArtistResolution(names) {
  names = (names && names.length) ? names : [
    "Prince",
    "Metallica",
    "Jessica Hernandez",
    "Therapy?",
    "Earth",
    "...And You Will Know Us By The Trail Of Dead"
  ];

  var settings = eeAppleSettings_();
  var mappings = eeIdentityMappings_();
  var report = [];

  names.forEach(function(name) {
    var analysis = {
      primaryArtists: [name],
      people: [],
      associatedPeople: [],
      existingAppleArtistIds: [],
      relationshipGraph: {nodes: [], edges: []}
    };

    var query = eePrimaryLookupQuery_(
      analysis,
      settings.storefront,
      "LISTEN",
      "album"
    );

    var response;
    var results = [];
    var queryError = "";

    try {
      response = eeAppleSearch_(query);
      results = (response && response.results) || [];
    } catch (error) {
      queryError = String(
        (error && (error.code || error.message)) || error || "UNKNOWN_ERROR"
      );
    }

    var subject = eeNorm_(name);
    var scores = {};

    results.forEach(function(raw) {
      var id = String(raw.artistId || "");
      if (!id) return;

      var rawName = String(raw.artistName || "");
      var normalizedName = eeNorm_(rawName);

      if (!scores[id]) {
        scores[id] = {
          artistId: id,
          artistName: rawName,
          normalizedName: normalizedName,
          score: 0,
          releases: 0,
          exactName: false,
          mappingBonus: 0,
          releaseBonus: 0,
          rejectedByMapping: false
        };
      }

      if (normalizedName === subject && !scores[id].exactName) {
        scores[id].exactName = true;
        scores[id].score += 30;
      }

      scores[id].releases += 1;
    });

    mappings.forEach(function(mapping) {
      if (eeNorm_(mapping.alias) !== subject) return;

      var id = String(mapping.artistId || "");

      if (mapping.status === "REJECTED") {
        if (scores[id]) {
          scores[id].rejectedByMapping = true;
          delete scores[id];
        }
        return;
      }

      if (scores[id]) {
        scores[id].score += 70;
        scores[id].mappingBonus += 70;
      }
    });

    var exactKeys = Object.keys(scores).filter(function(key) {
      return scores[key].exactName;
    });

    var rankedExact = exactKeys.slice().sort(function(a, b) {
      return scores[b].releases - scores[a].releases ||
        String(a).localeCompare(String(b));
    });

    var dominantExactId = null;

    if (rankedExact.length > 1) {
      var topExactReleases = scores[rankedExact[0]].releases;
      var secondExactReleases = scores[rankedExact[1]].releases;

      if (
        topExactReleases >= 6 &&
        topExactReleases >= secondExactReleases * 2 &&
        topExactReleases - secondExactReleases >= 4
      ) {
        dominantExactId = rankedExact[0];
      }
    }

    Object.keys(scores).forEach(function(key) {
      var candidate = scores[key];

      if (candidate.releases < 3) return;

      var bonus;

      if (
        candidate.exactName &&
        (exactKeys.length === 1 || key === dominantExactId)
      ) {
        bonus = 45;
      } else {
        bonus = 18;
      }

      candidate.score += bonus;
      candidate.releaseBonus += bonus;
    });

    var ranked = Object.keys(scores)
      .map(function(key) {
        return scores[key];
      })
      .sort(function(a, b) {
        return b.score - a.score ||
          b.releases - a.releases ||
          String(a.artistId).localeCompare(String(b.artistId));
      });

    var identity = eeResolveIdentity_(analysis, results);

    var rejectionReason = "RESOLVED";

    if (!ranked.length) {
      rejectionReason = queryError ? "APPLE_QUERY_ERROR" : "NO_ARTIST_CANDIDATES";
    } else if (ranked[0].score < 70) {
      rejectionReason = "BEST_SCORE_BELOW_70";
    } else if (
      ranked[1] &&
      ranked[0].score - ranked[1].score < 15
    ) {
      rejectionReason = "TOP_TWO_MARGIN_BELOW_15";
    } else if (!(identity && identity.artistId)) {
      rejectionReason = "RESOLVER_REJECTED";
    }

    var recommendationMap = {};
    var accepted = 0;
    var rejected = 0;

    results.forEach(function(raw) {
      if (eeAddCandidateToMap_(recommendationMap, raw, query, analysis)) {
        accepted += 1;
      } else {
        rejected += 1;
      }
    });

    var row = {
      input: name,
      normalizedInput: subject,
      query: {
        term: query.term,
        media: query.media,
        entity: query.entity,
        storefront: query.storefront
      },
      queryError: queryError || null,
      rawResultCount: results.length,
      exactNameArtistIds: exactKeys,
      dominantExactArtistId: dominantExactId,
      candidates: ranked.slice(0, 12),
      resolver: identity,
      decisionReason: rejectionReason,
      recommendationFilter: {
        acceptedRows: accepted,
        rejectedRows: rejected,
        uniqueAcceptedItems: Object.keys(recommendationMap).length
      }
    };

    report.push(row);
    console.log(JSON.stringify({
      type: "APPLE_ARTIST_RESOLUTION_DIAGNOSTIC",
      result: row
    }));
  });

  var summary = {
    status: "OK",
    readOnly: true,
    storefront: settings.storefront,
    artistsTested: report.length,
    results: report
  };

  console.log(JSON.stringify({
    type: "APPLE_ARTIST_RESOLUTION_DIAGNOSTIC_SUMMARY",
    summary: summary
  }));

  return summary;
}


function eeDiagnoseSparseExactArtistExamples() {
  return eeDiagnoseAppleArtistResolution([
    "The Crimson ProjeKct",
    "Jessica Hernandez"
  ]);
}


function eeDiagnoseAppleNoBlankFallbacks() {
  var cases=[
    {
      name:"GENRE_LABEL",
      expectedMode:"GENRE_FALLBACK",
      post:{
        id:"DIAGNOSTIC-GENRE-LABEL",
        url:"",
        title:"Electric Eye feature",
        labels:["Heavy Metal"],
        content:"<p>An article without a reliable artist identity.</p>"
      }
    },
    {
      name:"CONTENT_GENRE",
      expectedMode:"CONTENT_GENRE_FALLBACK",
      post:{
        id:"DIAGNOSTIC-CONTENT-GENRE",
        url:"",
        title:"Electric Eye feature",
        labels:[],
        content:"<p>This article discusses the death metal scene and the evolution of death metal in detail.</p>"
      }
    },
    {
      name:"SITE_FALLBACK",
      expectedMode:"SITE_FALLBACK",
      post:{
        id:"DIAGNOSTIC-SITE-FALLBACK",
        url:"",
        title:"Electric Eye feature",
        labels:[],
        content:"<p>An article with no identifiable artist and no useful genre terminology.</p>"
      }
    }
  ];

  var results=[];

  cases.forEach(function(testCase){
    var analysis={
      primaryArtistKeys:[],
      primaryArtists:[],
      people:[],
      identityConfidence:"NONE",
      articleType:"other"
    };

    var payload=eeAssemblePayloadFromCatalogues_(
      testCase.post,
      analysis,
      []
    );

    var categories=payload.categories||[],
        itemCount=categories.reduce(function(total,group){
          return total+(group.items||[]).length;
        },0),
        mode=String(
          (payload.diagnostics||{}).recommendationMode||""
        ),
        emptyClassification=
          (payload.diagnostics||{}).emptyClassification||null,
        passed=
          categories.length>0 &&
          itemCount>0 &&
          mode===testCase.expectedMode &&
          !emptyClassification;

    var row={
      case:testCase.name,
      expectedMode:testCase.expectedMode,
      actualMode:mode,
      categoryCount:categories.length,
      itemCount:itemCount,
      emptyClassification:emptyClassification,
      passed:passed,
      sampleItems:categories.length
        ?(categories[0].items||[]).slice(0,3).map(function(item){
          return {
            title:item.title||"",
            creator:item.creator||"",
            recommendationMode:item.recommendationMode||"",
            discoverySource:item.discoverySource||""
          };
        })
        :[]
    };

    results.push(row);

    console.log(JSON.stringify({
      type:"APPLE_NO_BLANK_FALLBACK_DIAGNOSTIC",
      result:row
    }));
  });

  var failed=results.filter(function(row){
    return !row.passed;
  });

  var summary={
    status:failed.length?"FAIL":"OK",
    readOnly:true,
    casesTested:results.length,
    passed:results.length-failed.length,
    failed:failed.length,
    results:results
  };

  console.log(JSON.stringify({
    type:"APPLE_NO_BLANK_FALLBACK_DIAGNOSTIC_SUMMARY",
    summary:summary
  }));

  return summary;
}


function eeDiagnoseContextualArtistResolver() {
  var settings=eeAppleSettings_();

  var cases=[
    {
      name:"WARGASM_UK",
      subject:"Wargasm",
      expectedArtistId:"1476730259",
      expectResolved:true,
      post:{
        id:"DIAGNOSTIC-WARGASM",
        url:"",
        title:"Wargasm interview",
        labels:["Rock"],
        content:
          "<p>Sam Matlock and Milkie Way discuss Wargasm and the band's music.</p>"
      }
    },
    {
      name:"THERAPY_PUNCTUATION",
      subject:"Therapy?",
      expectedArtistId:"13128523",
      expectResolved:true,
      post:{
        id:"DIAGNOSTIC-THERAPY",
        url:"",
        title:"Therapy? interview",
        labels:["Rock"],
        content:"<p>Therapy? discuss their music.</p>"
      }
    },
    {
      name:"EARTH_AMBIGUOUS",
      subject:"Earth",
      expectedArtistId:"",
      expectResolved:false,
      post:{
        id:"DIAGNOSTIC-EARTH",
        url:"",
        title:"Earth feature",
        labels:[],
        content:
          "<p>A feature about Earth without unique member or biographical evidence.</p>"
      }
    },
    {
      name:"JESSICA_HERNANDEZ",
      subject:"Jessica Hernandez",
      expectedArtistId:"732516020",
      expectResolved:true,
      post:{
        id:"DIAGNOSTIC-JESSICA-HERNANDEZ",
        url:"",
        title:"Jessica Hernandez interview",
        labels:[],
        content:"<p>Jessica Hernandez discusses her music.</p>"
      }
    },
    {
      name:"CRIMSON_PROJEKCT_NO_FALSE_DIRECT_ID",
      subject:"The Crimson ProjeKct",
      expectedArtistId:"",
      expectResolved:false,
      post:{
        id:"DIAGNOSTIC-CRIMSON-PROJEKCT",
        url:"",
        title:"The Crimson ProjeKct interview",
        labels:["Progressive Rock"],
        content:
          "<p>The Crimson ProjeKct discuss Adrian Belew, Tony Levin and King Crimson.</p>"
      }
    }
  ];

  var results=[];

  cases.forEach(function(testCase){
    var subject=testCase.subject;

    var artist={
      canonicalName:subject,
      appleArtistId:""
    };

    var analysis={
      primaryArtists:[subject],
      people:[],
      associatedPeople:[],
      existingAppleArtistIds:[],
      relationshipGraph:{
        nodes:[],
        edges:[]
      }
    };

    var query=eePrimaryLookupQuery_(
      analysis,
      settings.storefront,
      "LISTEN",
      "musicArtist"
    );

    var artistResponse=null,
        artistResults=[],
        appleError="";

    try{
      artistResponse=eeAppleSearch_(query);
      artistResults=(artistResponse&&artistResponse.results)||[];
    }catch(error){
      appleError=String(
        error&&error.code||
        error&&error.message||
        error||
        ""
      );
    }

    var contextRequired=
          eeDirectArtistContextRequired_(
            artist,
            artistResults
          ),
        contextProfile=null,
        contextError="";

    if(contextRequired){
      try{
        /*
         * Call the MusicBrainz resolver directly rather than
         * eeAcquireEntityProfile_(), so this diagnostic does not
         * save an acquired profile.
         */
        contextProfile=eeMusicBrainzResolve_(
          {
            name:subject,
            source:"CONTEXTUAL_RESOLVER_DIAGNOSTIC"
          },
          testCase.post
        );
      }catch(error){
        contextError=String(
          error&&error.message||
          error||
          ""
        );
      }
    }

    var identity=eeResolveDirectArtistIdentity_(
      artist,
      analysis,
      artistResults,
      contextProfile,
      contextRequired,
      contextError,
      settings.storefront
    );

    var actualArtistId=String(
      identity&&identity.artistId||""
    );

    var passed=testCase.expectResolved
      ?(
        actualArtistId===
          String(testCase.expectedArtistId)
      )
      :(
        actualArtistId===""
      );

    /*
     * Ambiguous Earth must specifically remain subject to contextual
     * protection rather than merely failing for unrelated reasons.
     */
    if(
      testCase.name==="EARTH_AMBIGUOUS" &&
      !contextRequired
    ){
      passed=false;
    }

    var row={
      case:testCase.name,
      subject:subject,
      expectedArtistId:
        testCase.expectedArtistId||null,
      actualArtistId:
        actualArtistId||null,
      passed:passed,
      appleError:appleError||null,
      rawArtistResultCount:artistResults.length,
      contextRequired:contextRequired,
      contextError:contextError||null,
      contextProfile:contextProfile
        ?{
          name:String(contextProfile.name||""),
          musicBrainzId:
            String(contextProfile.musicBrainzId||""),
          country:String(contextProfile.country||""),
          lifeSpan:contextProfile.lifeSpan||null,
          sameNameCandidateCount:
            Number(
              contextProfile.sameNameCandidateCount||1
            ),
          contextDisambiguated:
            !!contextProfile.contextDisambiguated,
          relationshipHits:
            contextProfile.relationshipHits||[]
        }
        :null,
      identity:identity,
      artistCandidates:
        artistResults.slice(0,15).map(function(raw){
          return {
            artistId:String(raw.artistId||""),
            artistName:String(raw.artistName||""),
            primaryGenreName:
              String(raw.primaryGenreName||"")
          };
        })
    };

    results.push(row);

    console.log(JSON.stringify({
      type:"APPLE_CONTEXTUAL_RESOLVER_DIAGNOSTIC",
      result:row
    }));
  });

  var failed=results.filter(function(row){
    return !row.passed;
  });

  var summary={
    status:failed.length?"FAIL":"OK",
    readOnly:true,
    casesTested:results.length,
    passed:results.length-failed.length,
    failed:failed.length,
    results:results
  };

  console.log(JSON.stringify({
    type:"APPLE_CONTEXTUAL_RESOLVER_DIAGNOSTIC_SUMMARY",
    summary:summary
  }));

  return summary;
}


function eeDiagnoseAppleMusicArtistSearchExamples() {
  var settings=eeAppleSettings_();
  var names=[
    "The Crimson ProjeKct",
    "Therapy?",
    "Earth",
    "Wargasm",
    "Jessica Hernandez"
  ];
  var report=[];

  names.forEach(function(name){
    var query={
      category:"LISTEN",
      media:"music",
      entity:"musicArtist",
      term:name,
      intent:"PRIMARY_ARTIST_IDENTITY",
      relationship:"primary artist identity",
      relationshipWeight:100,
      storefront:settings.storefront
    };

    var response,results=[],queryError="";
    try{
      response=eeAppleSearch_(query);
      results=response.results||[];
    }catch(error){
      queryError=String(error&&error.code||error&&error.message||error);
    }

    var subject=eeNorm_(name);
    var candidates=results.map(function(raw){
      var artistName=String(raw.artistName||raw.collectionName||raw.trackName||"");
      return {
        artistId:String(raw.artistId||raw.collectionArtistId||""),
        artistName:artistName,
        normalizedName:eeNorm_(artistName),
        exactName:eeNorm_(artistName)===subject,
        primaryGenreName:String(raw.primaryGenreName||""),
        artistLinkUrl:String(raw.artistLinkUrl||raw.collectionViewUrl||"")
      };
    });

    var exact=candidates.filter(function(value){
      return value.exactName&&value.artistId;
    });

    var row={
      input:name,
      normalizedInput:subject,
      query:{
        term:name,
        media:"music",
        entity:"musicArtist",
        storefront:settings.storefront
      },
      queryError:queryError||null,
      rawResultCount:results.length,
      exactMatches:exact,
      candidates:candidates.slice(0,15)
    };

    report.push(row);
    console.log(JSON.stringify({
      type:"APPLE_MUSIC_ARTIST_SEARCH_DIAGNOSTIC",
      result:row
    }));
  });

  var summary={
    status:"OK",
    readOnly:true,
    storefront:settings.storefront,
    artistsTested:report.length,
    results:report
  };

  console.log(JSON.stringify({
    type:"APPLE_MUSIC_ARTIST_SEARCH_DIAGNOSTIC_SUMMARY",
    summary:summary
  }));

  return summary;
}

/* Production archive worker. Configure one time-driven trigger manually. */
function eeBackfillWorker() {
  var settings=eeAppleSettings_();
  if(!settings.enabled)return {status:"DISABLED"};

  var started=Date.now(),safeStartCutoff=started+180000,iterations=0,stalled=0;
  var totals={ready:0,empty:0,error:0,skippedReady:0};
  var properties=PropertiesService.getScriptProperties();
  eeSetExecutionDeadline_(safeStartCutoff);

  while(Date.now()<safeStartCutoff){
    var before=Number(properties.getProperty("EE_APPLE_BACKFILL_INDEX")||1);
    var batch=eeBackfillBatch(true);
    iterations+=1;
    (batch.results||[]).forEach(function(item){
      if(item.status==="READY")totals.ready+=1;
      else if(item.status==="EMPTY")totals.empty+=1;
      else if(item.status==="ERROR")totals.error+=1;
      else if(item.status==="SKIPPED_READY")totals.skippedReady+=1;
    });

    if(batch.status==="RETRY_LATER")break;

    if(batch.status==="COMPLETE"){
      properties.setProperty("EE_APPLE_BACKFILL_COMPLETE","true");
      break;
    }
    var after=Number(properties.getProperty("EE_APPLE_BACKFILL_INDEX")||before);
    if(after<=before){
      stalled+=1;
      if(stalled>=2)break;
    }else stalled=0;
  }

  var retries=eeRetryStoredErrors_(safeStartCutoff);
  eeClearExecutionDeadline_();
  var result={
    status:Date.now()>=safeStartCutoff?"TIME_LIMIT":"OK",
    elapsedMs:Date.now()-started,
    iterations:iterations,
    totals:totals,
    retries:retries,
    cursor:Number(properties.getProperty("EE_APPLE_BACKFILL_INDEX")||1),
    primaryComplete:properties.getProperty("EE_APPLE_BACKFILL_COMPLETE")==="true",
    stalled:stalled
  };
  console.log(JSON.stringify(result));
  return result;
}

function eeFetchPostById_(postId) {
  var targetId = String(postId || "");
  var startIndex = 1;
  var batchSize = 500;

  while (true) {
    var posts = eeFetchPosts_(startIndex, batchSize);
    if (!posts.length) break;

    for (var i = 0; i < posts.length; i++) {
      if (String(posts[i].id) === targetId) return posts[i];
    }

    startIndex += posts.length;
  }

  throw new Error("Blogger post not found: " + targetId);
}

function eeFetchArtistRepresentativePost_(artist,preferredPostId) {
  var preferred=String(preferredPostId||""),
      artistKey=String((artist||{}).slug||""),
      missingPrefix="Blogger post not found: ";

  if(preferred){
    try{
      return eeFetchPostById_(preferred);
    }catch(error){
      var message=String(error&&error.message||error);
      if(message!==missingPrefix+preferred)throw error;
    }
  }

  var candidateIds={};

  ((artist||{}).articleIds||[]).forEach(function(postId){
    postId=String(postId||"");
    if(postId&&postId!==preferred)candidateIds[postId]=true;
  });

  var identityValues=eeArticleIdentitySheet_().getDataRange().getValues();

  for(var row=1;row<identityValues.length;row+=1){
    var keys=[];
    try{
      keys=JSON.parse(String(identityValues[row][4]||"[]"));
    }catch(error){
      continue;
    }

    if(keys.map(String).indexOf(artistKey)===-1)continue;

    var postId=String(identityValues[row][0]||"");
    if(postId&&postId!==preferred)candidateIds[postId]=true;
  }

  if(Object.keys(candidateIds).length){
    var startIndex=1,batchSize=500;

    while(true){
      var posts=eeFetchPosts_(startIndex,batchSize);
      if(!posts.length)break;

      for(var index=0;index<posts.length;index+=1){
        if(candidateIds[String(posts[index].id)])return posts[index];
      }

      startIndex+=posts.length;
    }
  }

  throw new Error(
    "Blogger representative post not found for artist: "+
    (artistKey||String((artist||{}).canonicalName||""))
  );
}

function eeRetryStoredErrors_(deadline) {
  if(PropertiesService.getScriptProperties().getProperty("EE_APPLE_BACKFILL_COMPLETE")!=="true")return {attempted:0,recovered:0,remaining:0};
  var sheet=eePayloadSheet_(),values=sheet.getDataRange().getValues();
  var attempted=0,recovered=0;
  for(var row=1;row<values.length&&Date.now()<deadline;row+=1){
    if(String(values[row][5])!=="ERROR")continue;
    var retryCount=Math.max(0,Number(values[row][7]||0));
    if(retryCount>=2)continue;
    attempted+=1;
    var postId=String(values[row][0]);
    try{
      var post=eeFetchPostById_(postId);
      var payload=eeProcessPost_(post,retryCount+1);
      if((payload.categories||[]).some(function(group){return (group.items||[]).length;}))recovered+=1;
    }catch(error){}
  }
  var current=sheet.getDataRange().getValues(),remaining=0;
  for(var index=1;index<current.length;index+=1)if(String(current[index][5])==="ERROR")remaining+=1;
  return {attempted:attempted,recovered:recovered,remaining:remaining};
}

function eeBackfillStatus() {
  var values=eePayloadSheet_().getDataRange().getValues();
  var counts={READY:0,EMPTY:0,ERROR:0},staleReady=0,latest="";
  for(var row=1;row<values.length;row+=1){
    var status=String(values[row][5]||"");
    if(status==="READY"&&!eeStoredPayloadHasRecommendations_(values[row][4]))staleReady+=1;
    else if(Object.prototype.hasOwnProperty.call(counts,status))counts[status]+=1;
    var generated=String(values[row][2]||"");
    if(generated>latest)latest=generated;
  }
  var properties=PropertiesService.getScriptProperties();
  var result={
    cursor:Number(properties.getProperty("EE_APPLE_BACKFILL_INDEX")||1),
    ready:counts.READY,
    empty:counts.EMPTY,
    error:counts.ERROR,
    staleReady:staleReady,
    totalStoredRows:Math.max(0,values.length-1),
    primaryComplete:properties.getProperty("EE_APPLE_BACKFILL_COMPLETE")==="true",
    mostRecentGeneratedAt:latest||null
  };
  console.log(JSON.stringify(result));
  return result;
}

function eeRefreshPayloadForPostId(postId) {
  postId=String(postId||"");
  if(!/^[0-9]+$/.test(postId))throw new Error("Numeric Blogger postId required");
  var properties=PropertiesService.getScriptProperties();
  eeSetExecutionDeadline_(Date.now()+180000);
  try{
    var post=eeFetchPostById_(postId);
    var payload=eeProcessPost_(post,0);
    return {postId:postId,status:eePayloadHasRecommendations_(payload)?"READY":"EMPTY",generationVersion:payload.generationVersion||1,categoryCounts:(payload.categories||[]).map(function(group){return [group.category,group.items.length];}),emptyClassification:(payload.diagnostics||{}).emptyClassification||null};
  }finally{eeClearExecutionDeadline_();}
}

function eeRefreshConfiguredPostIds() {
  var properties=PropertiesService.getScriptProperties(),
      raw=String(
        properties.getProperty(
          "EE_APPLE_TARGETED_REFRESH_POST_IDS"
        )||""
      ).trim();

  if(!raw){
    throw new Error(
      "EE_APPLE_TARGETED_REFRESH_POST_IDS is not configured"
    );
  }

  var ids=eeUnique_(
    raw.split(/[\s,;]+/).filter(Boolean)
  ).filter(function(value){
    return /^[0-9]+$/.test(value);
  });

  if(!ids.length){
    throw new Error(
      "No valid numeric Blogger post IDs configured"
    );
  }

  if(ids.length>20){
    throw new Error(
      "Targeted refresh is limited to 20 post IDs per run"
    );
  }

  var started=Date.now(),
      cutoff=started+180000,
      results=[];

  eeSetExecutionDeadline_(cutoff);

  try{
    for(
      var index=0;
      index<ids.length && Date.now()<cutoff;
      index+=1
    ){
      var postId=ids[index];

      try{
        var post=eeFetchPostById_(postId),
            payload=eeProcessPost_(post,0),
            categories={LISTEN:0,WATCH:0,READ:0};

        (payload.categories||[]).forEach(function(group){
          var key=String(group.category||"").toUpperCase();

          if(
            Object.prototype.hasOwnProperty.call(
              categories,
              key
            )
          ){
            categories[key]=(group.items||[]).length;
          }
        });

        results.push({
          postId:postId,
          title:String(post.title||""),
          status:eePayloadHasRecommendations_(payload)
            ?"READY"
            :"EMPTY",
          generationVersion:
            payload.generationVersion||1,
          recommendationMode:
            String(
              (payload.diagnostics||{}).recommendationMode||
              ""
            ),
          primaryArtists:
            ((payload.subject||{}).primaryArtists)||[],
          artistId:
            String(
              (payload.identity||{}).artistId||
              ""
            )||null,
          identityLevel:
            String(
              (payload.identity||{}).level||
              ""
            )||null,
          categories:categories,
          emptyClassification:
            (payload.diagnostics||{}).emptyClassification||
            null
        });
      }catch(error){
        results.push({
          postId:postId,
          status:"ERROR",
          error:String(
            error&&error.code||
            error&&error.message||
            error
          )
        });
      }
    }
  }finally{
    eeClearExecutionDeadline_();
  }

  var summary={
    status:results.some(function(row){
      return row.status==="ERROR";
    })?"PARTIAL":"OK",
    configured:ids.length,
    processed:results.length,
    results:results
  };

  console.log(JSON.stringify({
    type:"APPLE_TARGETED_REFRESH",
    summary:summary
  }));

  return summary;
}


function eeRefreshRowsWorker_(wantedStatus,cursorProperty) {
  var properties=PropertiesService.getScriptProperties(),started=Date.now(),cutoff=started+180000;
  eeSetExecutionDeadline_(cutoff);
  try{
    var values=eePayloadSheet_().getDataRange().getValues();
    var cursor=Math.max(1,Number(properties.getProperty(cursorProperty)||1)),processed=0,failed=0;
    for(var row=cursor;row<values.length&&Date.now()<cutoff;row+=1){
      properties.setProperty(cursorProperty,String(row+1));
      if(String(values[row][5])!==wantedStatus)continue;
      try{eeProcessPost_(eeFetchPostById_(String(values[row][0])),0);processed+=1;}catch(error){failed+=1;}
    }
    if(Number(properties.getProperty(cursorProperty)||1)>=values.length)properties.setProperty(cursorProperty,"1");
    var result={status:Date.now()>=cutoff?"TIME_LIMIT":"OK",wantedStatus:wantedStatus,processed:processed,failed:failed,cursor:Number(properties.getProperty(cursorProperty)||1)};
    console.log(JSON.stringify(result));return result;
  }finally{eeClearExecutionDeadline_();}
}

function eeRefreshReadyWorker() {return eeRefreshRowsWorker_("READY","EE_APPLE_REFRESH_READY_INDEX");}
function eeRefreshEmptyWorker() {return eeRefreshRowsWorker_("EMPTY","EE_APPLE_REFRESH_EMPTY_INDEX");}

function eeExplainPayloadForPostId(postId) {
  postId=String(postId||"");
  if(!/^[0-9]+$/.test(postId))throw new Error("Numeric Blogger postId required");
  var properties=PropertiesService.getScriptProperties();
  eeSetExecutionDeadline_(Date.now()+180000);
  try{
    var post=eeFetchPostById_(postId),payload=eeGeneratePayload_(post),diagnostics=payload.diagnostics||{};
    var result={title:post.title,primaryArtists:(payload.subject||{}).primaryArtists||[],people:(payload.subject||{}).people||[],identity:payload.identity||null,searchIntents:diagnostics.searchIntents||[],rawResultCount:diagnostics.rawResultCount||0,rejectedCount:diagnostics.rejectedCount||0,majorRejectionReasons:diagnostics.rejectionReasons||{},finalCategoryCounts:diagnostics.finalCategoryCounts||{},emptyClassification:diagnostics.emptyClassification||null};
    console.log(JSON.stringify(result));return result;
  }finally{eeClearExecutionDeadline_();}
}

function eeRefreshCannibalCorpseDeicide() {
  return eeRefreshPayloadForPostId("4673798082435005767");
}
