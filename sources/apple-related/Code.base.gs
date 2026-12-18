var EE_APPLE_CONFIG = Object.freeze({
  enabled: true,
  blogId: "8469240496875020286",
  feedUrl: "https://www.electriceyerock.com/feeds/posts/default",
  storefront: "FR",
  searchLimit: 50,
  categoryLimit: 24,
  minimumRequestIntervalMs: 3100,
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

function eeAppleSearch_(query) {
  var params = {
    term: query.term,
    country: String(query.storefront || EE_APPLE_CONFIG.storefront).toLowerCase(),
    media: query.media,
    entity: query.entity,
    limit: Math.min(EE_APPLE_CONFIG.searchLimit, 200),
    lang: "fr_fr",
    explicit: "Yes"
  };
  var queryString = Object.keys(params).map(function(key){ return encodeURIComponent(key) + "=" + encodeURIComponent(params[key]); }).join("&");
  var url = "https://itunes.apple.com/search?" + queryString;
  var digest = Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, url)).slice(0, 40);
  var cache = CacheService.getScriptCache();
  var cached = cache.get("apple-search:" + digest);
  if (cached) return JSON.parse(cached);
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var properties = PropertiesService.getScriptProperties();
    var last = Number(properties.getProperty("EE_APPLE_LAST_REQUEST_AT") || 0);
    var wait = Math.max(0, EE_APPLE_CONFIG.minimumRequestIntervalMs - (Date.now() - last));
    if (wait) Utilities.sleep(wait);
    var response = UrlFetchApp.fetch(url, { muteHttpExceptions: true, headers: { Accept: "application/json" } });
    properties.setProperty("EE_APPLE_LAST_REQUEST_AT", String(Date.now()));
    if (response.getResponseCode() !== 200) throw new Error("Apple Search API returned " + response.getResponseCode());
    var value = JSON.parse(response.getContentText());
    var cacheText = JSON.stringify(value);
    if (cacheText.length < 95000) cache.put("apple-search:" + digest, cacheText, 21600);
    return value;
  } finally { lock.releaseLock(); }
}


function eeAppleLookup_(query) {
  var ids=eeUnique_((query.ids||[]).map(String).filter(Boolean)).slice(0,200);

  if(!ids.length){
    return {resultCount:0,results:[]};
  }

  var params={
    id:ids.join(","),
    country:String(query.storefront||EE_APPLE_CONFIG.storefront).toLowerCase(),
    entity:query.entity||"",
    limit:Math.min(EE_APPLE_CONFIG.searchLimit,200)
  };

  var queryString=Object.keys(params)
    .filter(function(key){return params[key]!=="";})
    .map(function(key){
      return encodeURIComponent(key)+"="+encodeURIComponent(params[key]);
    })
    .join("&");

  var url="https://itunes.apple.com/lookup?"+queryString;
  var digest=Utilities.base64EncodeWebSafe(
    Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256,url)
  ).slice(0,40);

  var cache=CacheService.getScriptCache();
  var cacheKey="apple-lookup:"+digest;
  var cached=cache.get(cacheKey);

  if(cached)return JSON.parse(cached);

  var lock=LockService.getScriptLock();
  lock.waitLock(30000);

  try{
    cached=cache.get(cacheKey);
    if(cached)return JSON.parse(cached);

    var properties=PropertiesService.getScriptProperties();
    var last=Number(properties.getProperty("EE_APPLE_LAST_REQUEST_AT")||0);
    var wait=Math.max(
      0,
      EE_APPLE_CONFIG.minimumRequestIntervalMs-(Date.now()-last)
    );

    if(wait)Utilities.sleep(wait);

    var response=UrlFetchApp.fetch(url,{
      muteHttpExceptions:true,
      headers:{Accept:"application/json"}
    });

    properties.setProperty("EE_APPLE_LAST_REQUEST_AT",String(Date.now()));

    if(response.getResponseCode()!==200){
      throw new Error("Apple Lookup API returned "+response.getResponseCode());
    }

    var value=JSON.parse(response.getContentText());
    var cacheText=JSON.stringify(value);

    if(cacheText.length<95000){
      cache.put(cacheKey,cacheText,21600);
    }

    return value;
  }finally{
    lock.releaseLock();
  }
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

function eeAppleTvPush_(items, seen, raw, storefront, subject) {
  var id=String(raw.id||"");
  var title=String(raw.title||"").trim();
  var url=String(raw.url||"").trim();

  if(!id||!title||!url||seen[id])return;
  if(!subject||!eeContains_(title,subject))return;

  seen[id]=true;

  items.push({
    stableId:id,
    title:title,
    canonicalAppleUrl:url,
    url:url,
    artworkUrl:String(raw.artworkUrl||""),
    creator:"",
    mediaType:String(raw.mediaType||"Film"),
    description:"",
    storefront:String(storefront||"FR").toUpperCase(),
    category:"WATCH",
    relevanceTier:"DIRECT",
    relevanceScore:96,
    relevanceReason:"Apple TV title directly concerns the article subject.",
    relationshipContext:"Apple TV title directly concerns the article subject.",
    price:null,
    discoverySource:"APPLE_TV_PUBLIC_SEARCH"
  });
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
          mediaType:/série|series|show/i.test(mediaType)?"TV Show":"Film"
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
    typeof EE_APPLE_THEME_EXACT_TITLE!=="undefined" &&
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

  var response=UrlFetchApp.fetch(url,{
    muteHttpExceptions:true,
    headers:{"User-Agent":"Mozilla/5.0"}
  });

  if(response.getResponseCode()!==200){
    throw new Error("Apple TV public search returned "+response.getResponseCode());
  }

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

function eeProcessPost_(post) {

  if (!eeAppleSettings_().enabled) {
    return {
      schemaVersion: 1,
      postId: String(post.id),
      categories: []
    };
  }

  try {

    var payload = eeGeneratePayload_(post);
    var hasRecommendations =
      Array.isArray(payload.categories) &&
      payload.categories.some(function(group) {
        return Array.isArray(group.items) && group.items.length;
      });

    if (hasRecommendations) {
      eePutPayload_(post, payload, "READY", "");
    } else {
      eePutPayload_(post, payload, "EMPTY", "No qualifying recommendations generated");
    }

    return payload;

  } catch(error) {

    try {
      eePutPayload_(
        post,
        {
          schemaVersion: 1,
          postId: String(post.id),
          categories: []
        },
        "ERROR",
        String(error && error.message || error)
      );
    } catch(storeError) {}

    throw error;

  }

}

function eeBackfillBatch() {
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

    console.log(JSON.stringify(completeResult, null, 2));
    return completeResult;
  }

  var results = [];

  posts.forEach(function(post) {
    try {
      var existing = eeGetPayload_(post.id);

      if (existing && Array.isArray(existing.categories) && existing.categories.length) {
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
      results.push({
        postId:String(post.id),
        title:post.title,
        status:"ERROR",
        error:String(error && error.message || error)
      });
    }
  });

  var next = start + posts.length;
  properties.setProperty("EE_APPLE_BACKFILL_INDEX", String(next));

  var result = {
    status:"OK",
    startIndex:start,
    fetched:posts.length,
    nextIndex:next,
    results:results
  };

  console.log(JSON.stringify(result, null, 2));

  return result;
}

function eeProcessNewestPosts() {
  if (!eeAppleSettings_().enabled) return {status:"DISABLED"};

  var posts = eeFetchPosts_(1, 10);
  var results = [];

  posts.forEach(function(post) {
    try {
      var existingNewest = eeGetPayload_(post.id);

      if (existingNewest && Array.isArray(existingNewest.categories) && existingNewest.categories.length) {
        results.push({postId:String(post.id),status:"SKIPPED_READY"});
        return;
      }

      var payload = eeProcessPost_(post);
      results.push({
        postId:String(post.id),
        status:"READY",
        categories:(payload.categories || []).map(function(group){return [group.category,group.items.length];})
      });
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
  var generic=/^(?:news|review|album review|record review|concert review|live review|interview|obituary|r\.?i\.?p\.?|music|rock|hard rock|classic rock|alternative rock|indie rock|progressive rock|prog|blues|blues rock|metal|heavy metal|death metal|black metal|thrash metal|doom metal|country|folk|americana|pop|punk|punk rock|hardcore|jazz|electronic|electronica|hip[- ]?hop|rap|r&b|soul|funk|reggae|ska|festival|tour|video|playlist|friday'?s playlist)$/i;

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
  var generic=/^(?:news|review|album review|record review|concert|concert review|live report|live review|interview|obituary|r\.?i\.?p\.?|music|rock|hard rock|classic rock|alternative rock|indie rock|progressive rock|prog|blues|blues rock|metal|heavy metal|country|folk|americana|pop|punk|jazz|electronic|festival|tour|video|photos?|playlist|friday'?s playlist)$/i;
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

function eeSaveEntityProfile_(profile) {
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
function eeSaveIdentityMapping_(record) {
  var records=eeIdentityMappings_().filter(function(value){return !(eeNorm_(value.alias)===eeNorm_(record.alias)&&String(value.artistId)===String(record.artistId));});
  records.push(record);PropertiesService.getScriptProperties().setProperty("EE_APPLE_IDENTITY_MAPPINGS",JSON.stringify(records));return record;
}
function eeResolveIdentity_(analysis, musicResults) {
  var subject=analysis.primaryArtists[0]||"", existingId=String((analysis.existingAppleArtistIds||[])[0]||""), mappings=eeIdentityMappings_(), scores={};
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
  if (sheet.getLastRow() === 0) sheet.appendRow(["postId", "canonicalUrl", "generatedAt", "storefront", "payloadJson", "status", "error"]);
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

function eeGetPayload_(postId) {
  var key = "ee-apple-payload:" + String(postId);
  var cached = CacheService.getScriptCache().get(key);
  if (cached) return eeDecodePayloadCell_(cached);

  var values = eePayloadSheet_().getDataRange().getValues();
  for (var row = 1; row < values.length; row += 1) {
    if (String(values[row][0]) === String(postId) && values[row][5] === "READY") {
      var stored = String(values[row][4] || "");
      if (!stored) return null;

      var payload = eeDecodePayloadCell_(stored);
      CacheService.getScriptCache().put(
        key,
        stored,
        EE_APPLE_CONFIG.payloadCacheSeconds
      );
      return payload;
    }
  }
  return null;
}

function eePutPayload_(post, payload, status, error) {
  var sheet = eePayloadSheet_();
  var values = sheet.getDataRange().getValues();
  var target = values.length + 1;

  for (var row = 1; row < values.length; row += 1) {
    if (String(values[row][0]) === String(post.id)) {
      target = row + 1;
      break;
    }
  }

  var storedPayload = eeEncodePayloadCell_(payload);

  sheet.getRange(target, 1, 1, 7).setValues([[
    String(post.id),
    post.url || "",
    new Date().toISOString(),
    payload.storefront || EE_APPLE_CONFIG.storefront,
    storedPayload,
    status,
    error || ""
  ]]);

  CacheService.getScriptCache().remove(
    "ee-apple-payload:" + String(post.id)
  );
}

function eeNorm_(value) { return String(value || "").toLowerCase().replace(/[’‘]/g, "'").replace(/[^a-z0-9'+]+/g, " ").replace(/\s+/g, " ").trim(); }
function eeContains_(value, term) { return (" " + eeNorm_(value) + " ").indexOf(" " + eeNorm_(term) + " ") !== -1; }
function eeUnique_(values) { var seen={};return (values||[]).map(function(value){return String(value||"").trim();}).filter(function(value){var key=eeNorm_(value);if(!key||seen[key])return false;seen[key]=true;return true;}); }
/**
 * Cross-check editorial and backdated article subjects against the same
 * published artist terms used by Electric Eye's article autolinker.
 * The index is evidence of canonical identity, not a substitute for title
 * and article-content corroboration.
 */
function eeIndexCorroboratedArtist_(post) {
  var cache=CacheService.getScriptCache(),
      text=cache.get("ee-artist-index-terms-v1");
  if(!text){
    try{
      var response=UrlFetchApp.fetch(
        "https://archive.electriceyerock.com/proof/electric-eye-artist-lookup.js",
        {muteHttpExceptions:true}
      );
      if(response.getResponseCode()!==200)return "";
      var source=response.getContentText(),
          start="window.ElectricEyeArtistLookup=Object.freeze(",
          startAt=source.indexOf(start);
      if(startAt<0)return "";
      var remainder=source.slice(startAt+start.length),
          closeAt=remainder.indexOf(");");
      if(closeAt<0)return "";
      text=JSON.stringify(JSON.parse(remainder.slice(0,closeAt)).terms||{});
      if(text.length<95000)cache.put("ee-artist-index-terms-v1",text,21600);
    }catch(error){return "";}
  }
  var terms=JSON.parse(text),
      title=String(post.title||""),
      titleNorm=eeNorm_(title),
      suffix=eeNorm_(title.split(/\\s*[:–—]\\s*/).pop()),
      body=eeNorm_(String(post.content||"").replace(/<[^>]+>/g," ")),
      labels=(post.labels||[]).map(eeNorm_),
      candidates=[];
  Object.keys(terms).forEach(function(name){
    var normalized=eeNorm_(name);
    if(normalized.length<6)return;
    if(!eeContains_(titleNorm,name))return;
    var corroborated=labels.indexOf(normalized)!==-1;
    if(!corroborated&&suffix===normalized){
      corroborated=body.split(normalized).length-1>=2;
    }
    if(corroborated)candidates.push(name);
  });
  candidates.sort(function(a,b){return b.length-a.length;});
  if(candidates.length>1&&candidates[0].length===candidates[1].length&&terms[candidates[0]]!==terms[candidates[1]])return "";
  return candidates[0]||"";
}
function eeEntityProfiles_() { try{return JSON.parse(PropertiesService.getScriptProperties().getProperty("EE_APPLE_ENTITY_PROFILES")||"[]");}catch(error){return [];} }
function eeEntityHints_(post) {
  var explicit = post.entityHints || post.entities || null;
  if (explicit) return explicit;

  var role = eeTitleRoleRelationship_(post);
  var indexArtist = eeIndexCorroboratedArtist_(post);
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
    var primaryArtists = eeUnique_([indexArtist].concat(strongSignalArtists, fallbackArtists || []));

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

  var primary = role ? [role.artist] : (indexArtist ? [indexArtist] : []);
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
  ).map(eeNorm_);

  return {
    postId: String(post.id),
    canonicalUrl: post.url || "",
    title: post.title || "",
    primaryArtists: primaryArtists,
    people: eeUnique_(hints.people || []).map(eeNorm_),
    associatedPeople: eeUnique_(hints.associatedPeople || hints.members || []).map(eeNorm_),
    existingAppleArtistIds: eeUnique_(hints.existingAppleArtistIds || []).map(String),
    relationshipGraph: graph
  };

}
function eeSearchPlan_(analysis, storefront) {
  if(!analysis.relationshipGraph.nodes.length)return [];
  var primary=analysis.primaryArtists[0]||"",plan=[],seen={};
  function add(node,category,media,entity){var key=[category,media,entity,node.normalizedName,storefront].join("|");if(seen[key])return;seen[key]=true;plan.push({category:category,media:media,entity:entity,term:node.name,intent:node.type,relationship:node.relationship,relationshipWeight:node.weight,storefront:storefront});}
  analysis.relationshipGraph.nodes.filter(function(node){return node.weight>=76;}).forEach(function(node){add(node,"LISTEN","music","album");add(node,"WATCH","music","musicVideo");add(node,"READ","ebook","ebook");add(node,"READ","audiobook","audiobook");});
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
  var primary=analysis.primaryArtists[0]||"";
  var exactPrimaryCreator=eeNorm_(creator)===primary;
  var relationshipMatch=query.relationshipWeight&&(
    query.category==="LISTEN"
      ? eeNorm_(creator)===eeNorm_(query.term)
      : query.category==="READ"
        ? (eeNorm_(creator)===eeNorm_(query.term)||(query.intent==="PERSON"&&eeContains_(title,query.term)))
        : query.category==="WATCH"&&query.entity==="musicVideo"
          ? eeNorm_(creator)===eeNorm_(query.term)
          : (eeContains_(creator,query.term)||eeContains_(title,query.term))
  );
  var score=0,tier="",reason="",readFallback=false;

  if(query.category==="READ"){
    var earlyReadTitle=eeNorm_(title);
    var earlyPrimaryPattern=primary?primary.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"):"";
    if(/my dead dad|types of jokes|humor techniques/.test(earlyReadTitle))return null;
    if(earlyPrimaryPattern&&new RegExp("\\bv\\s+"+earlyPrimaryPattern+"\\b").test(earlyReadTitle))return null;
  }

  if(query.category==="LISTEN"&&exactPrimaryCreator){
    score=/greatest|compilation|karaoke|tribute/i.test(title)?93:96;
    tier="DIRECT";
    reason="Official release by the primary artist in the configured storefront.";
  } else if(query.category==="WATCH"&&query.entity==="musicVideo"&&exactPrimaryCreator){
    score=96;
    tier="DIRECT";
    reason="Official Apple Music video by the primary artist in the configured storefront.";
  } else {
    for(var subjectIndex=0;subjectIndex<analysis.people.length&&!score;subjectIndex+=1){
      if(eeContains_(title,analysis.people[subjectIndex])){
        score=92;tier="DIRECT";reason="Apple title directly names the article subject.";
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
    var watchSpecific=eeContains_(title,primary)||eeNorm_(fullDescription).split(primary).length>2;
    if(!watchSpecific)return null;
    score=94;
    tier="DIRECT";
    reason="Title or Apple description is specifically about the primary artist.";
  }

  var minimum={LISTEN:82,WATCH:78,READ:60}[query.category];
  if(!id||!title||!url||score<minimum||(query.category==="LISTEN"&&/\s-\sSingle$/i.test(title)))return null;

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
    url:eeAffiliateUrl_(query.category,url),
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

  if(category==="WATCH"&&/(^|\.)tv\.apple\.com$/.test(host)){
    var tvUrl=eeAppleAffiliateSetParam_(raw,"at","1010lScn");
    tvUrl=eeAppleAffiliateSetParam_(tvUrl,"ct","ee-related");
    return tvUrl;
  }

  return raw;
}

function eeApplyReadFallbackPolicy_(items){
  var stronger=items.filter(function(item){return !item.readFallback;});
  return stronger.length>=8?stronger:items;
}

function eePrimaryExactArtistIds_(analysis,rows){
  var primary=analysis.primaryArtists[0]||"";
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
  if(!item)return;

  var key=(item.category==="LISTEN"||item.category==="WATCH")
    ? item.category+":"+eeNorm_(item.creator)+"|"+eeNorm_(item.title)
    : item.category+":"+item.stableId;

  if(!map[key]||item.relevanceScore>map[key].relevanceScore){
    map[key]=item;
  }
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

function eeGeneratePayload_(post) {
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
  var map={};
  var musicResults=[];

  plan.forEach(function(query){
    var response=eeAppleSearch_(query);

    if(query.category==="LISTEN"){
      musicResults=musicResults.concat(response.results||[]);
    }

    (response.results||[]).forEach(function(raw){
      eeAddCandidateToMap_(map,raw,query,analysis);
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
          eeNorm_(raw.artistName||"")===(analysis.primaryArtists[0]||"");
      });

      musicResults=musicResults.concat(expandedAlbums);
    }catch(error){
      expandedAlbums=[];
    }
  }

  var identity=eeResolveIdentity_(analysis,musicResults);

  if(identity.level==="HIGH"){
    Object.keys(map).forEach(function(key){
      var item=map[key];

      if(
        item.relevanceTier==="DIRECT" &&
        (item.category==="LISTEN"||item.category==="WATCH") &&
        item.appleArtistId &&
        String(item.appleArtistId)!==String(identity.artistId) &&
        eeNorm_(item.creator||"")===(analysis.primaryArtists[0]||"")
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
      }catch(error){
        directAlbumRows=[];
      }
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
      }catch(error){}
    }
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
      return order[a.relevanceTier]-order[b.relevanceTier] ||
        b.relevanceScore-a.relevanceScore ||
        a.title.localeCompare(b.title) ||
        String(a.stableId).localeCompare(String(b.stableId));
    });

    groups[category]=groups[category].slice(
      0,
      Math.min(EE_APPLE_CONFIG.categoryLimit,24)
    );

    if(groups[category].length){
      categories.push({category:category,items:groups[category]});
    }
  });

  return {
    schemaVersion:1,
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
    categories:categories
  };
}

function doGet(event) {
  var params=(event&&event.parameter)||{}, callback=String(params.callback||"");
  var output={schemaVersion:1,postId:String(params.postId||""),categories:[]};

  if (params.action === "payload" && params.postId && eeApplePostAllowed_(params.postId)) {
    output=eeGetPayload_(params.postId)||output;
  }

  var body=JSON.stringify(output);

  if (callback && /^[A-Za-z_$][0-9A-Za-z_$]{0,80}$/.test(callback)) {
    return ContentService.createTextOutput(callback+"("+body+");").setMimeType(ContentService.MimeType.JAVASCRIPT);
  }

  return ContentService.createTextOutput(body).setMimeType(ContentService.MimeType.JSON);
}

/**
 * READ-ONLY diagnostic for Apple artist identity resolution.
 *
 * Does not write Artist Catalogue, Article Identity, or Payload rows.
 * It exposes the exact Apple query, candidate artist IDs, release counts,
 * resolver scores, confidence decision, and recommendation-candidate yield.
 */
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

function eeRetryBackfillFrom9() {
  PropertiesService.getScriptProperties()
    .setProperty("EE_APPLE_BACKFILL_INDEX", "9");
}
function eeDebugBackfill9() {
  var posts = eeFetchPosts_(9, 1);
  if (!posts.length) {
    console.log("NO POST");
    return;
  }

  var post = posts[0];
  var analysis = eeArticleAnalysis_(post);
  var settings = eeAppleSettings_();
  var plan = eeSearchPlan_(analysis, settings.storefront);

  console.log(JSON.stringify({
    postId: String(post.id),
    title: post.title,
    analysis: analysis,
    searchPlan: plan
  }, null, 2));
}
function eeDebugSignals9() {
  var posts = eeFetchPosts_(9, 1);
  var post = posts[0];

  console.log(JSON.stringify({
    title: post.title,
    labels: post.labels || [],
    signals: eeEntitySignalCandidates_(post),
    fallbackArtists: eeAppleLabelFallbackArtists_(post)
  }, null, 2));
}
function eeDebugAnalysis9() {
  var post = eeFetchPosts_(9, 1)[0];
  Logger.log(JSON.stringify(eeArticleAnalysis_(post), null, 2));
}


function eeFinalTest9() {
  var post = eeFetchPosts_(9, 1)[0];
  var payload = eeProcessPost_(post);

  var counts = {};
  (payload.categories || []).forEach(function(group) {
    counts[group.category] = (group.items || []).length;
  });

  console.log(JSON.stringify({
    title: post.title,
    primaryArtists: payload.subject && payload.subject.primaryArtists,
    identity: payload.identity,
    categoryCounts: counts
  }, null, 2));
}
