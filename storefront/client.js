/* Country selection; no external geolocation request or personal data storage.
 * Optional own endpoint can return {"country":"GB"}. Default browser estimate
 * is based on the public-domain IANA timezone table and explicit locale region. */
(function(root){
  "use strict";
  var markets={fr:"France",us:"United States",gb:"United Kingdom",ca:"Canada",de:"Germany",au:"Australia"};
  var zones={"Europe/Andorra":"ad","Asia/Dubai":"ae","Asia/Kabul":"af","America/Antigua":"ag","America/Anguilla":"ai","Europe/Tirane":"al","Asia/Yerevan":"am","Africa/Luanda":"ao","Antarctica/McMurdo":"aq","Antarctica/Casey":"aq","Antarctica/Davis":"aq","Antarctica/DumontDUrville":"aq","Antarctica/Mawson":"aq","Antarctica/Palmer":"aq","Antarctica/Rothera":"aq","Antarctica/Syowa":"aq","Antarctica/Troll":"aq","Antarctica/Vostok":"aq","America/Argentina/Buenos_Aires":"ar","America/Argentina/Cordoba":"ar","America/Argentina/Salta":"ar","America/Argentina/Jujuy":"ar","America/Argentina/Tucuman":"ar","America/Argentina/Catamarca":"ar","America/Argentina/La_Rioja":"ar","America/Argentina/San_Juan":"ar","America/Argentina/Mendoza":"ar","America/Argentina/San_Luis":"ar","America/Argentina/Rio_Gallegos":"ar","America/Argentina/Ushuaia":"ar","Pacific/Pago_Pago":"as","Europe/Vienna":"at","Australia/Lord_Howe":"au","Antarctica/Macquarie":"au","Australia/Hobart":"au","Australia/Melbourne":"au","Australia/Sydney":"au","Australia/Broken_Hill":"au","Australia/Brisbane":"au","Australia/Lindeman":"au","Australia/Adelaide":"au","Australia/Darwin":"au","Australia/Perth":"au","Australia/Eucla":"au","America/Aruba":"aw","Europe/Mariehamn":"ax","Asia/Baku":"az","Europe/Sarajevo":"ba","America/Barbados":"bb","Asia/Dhaka":"bd","Europe/Brussels":"be","Africa/Ouagadougou":"bf","Europe/Sofia":"bg","Asia/Bahrain":"bh","Africa/Bujumbura":"bi","Africa/Porto-Novo":"bj","America/St_Barthelemy":"bl","Atlantic/Bermuda":"bm","Asia/Brunei":"bn","America/La_Paz":"bo","America/Kralendijk":"bq","America/Noronha":"br","America/Belem":"br","America/Fortaleza":"br","America/Recife":"br","America/Araguaina":"br","America/Maceio":"br","America/Bahia":"br","America/Sao_Paulo":"br","America/Campo_Grande":"br","America/Cuiaba":"br","America/Santarem":"br","America/Porto_Velho":"br","America/Boa_Vista":"br","America/Manaus":"br","America/Eirunepe":"br","America/Rio_Branco":"br","America/Nassau":"bs","Asia/Thimphu":"bt","Africa/Gaborone":"bw","Europe/Minsk":"by","America/Belize":"bz","America/St_Johns":"ca","America/Halifax":"ca","America/Glace_Bay":"ca","America/Moncton":"ca","America/Goose_Bay":"ca","America/Blanc-Sablon":"ca","America/Toronto":"ca","America/Iqaluit":"ca","America/Atikokan":"ca","America/Winnipeg":"ca","America/Resolute":"ca","America/Rankin_Inlet":"ca","America/Regina":"ca","America/Swift_Current":"ca","America/Edmonton":"ca","America/Cambridge_Bay":"ca","America/Inuvik":"ca","America/Vancouver":"ca","America/Creston":"ca","America/Dawson_Creek":"ca","America/Fort_Nelson":"ca","America/Whitehorse":"ca","America/Dawson":"ca","Indian/Cocos":"cc","Africa/Kinshasa":"cd","Africa/Lubumbashi":"cd","Africa/Bangui":"cf","Africa/Brazzaville":"cg","Europe/Zurich":"ch","Africa/Abidjan":"ci","Pacific/Rarotonga":"ck","America/Santiago":"cl","America/Coyhaique":"cl","America/Punta_Arenas":"cl","Pacific/Easter":"cl","Africa/Douala":"cm","Asia/Shanghai":"cn","Asia/Urumqi":"cn","America/Bogota":"co","America/Costa_Rica":"cr","America/Havana":"cu","Atlantic/Cape_Verde":"cv","America/Curacao":"cw","Indian/Christmas":"cx","Asia/Nicosia":"cy","Asia/Famagusta":"cy","Europe/Prague":"cz","Europe/Berlin":"de","Europe/Busingen":"de","Africa/Djibouti":"dj","Europe/Copenhagen":"dk","America/Dominica":"dm","America/Santo_Domingo":"do","Africa/Algiers":"dz","America/Guayaquil":"ec","Pacific/Galapagos":"ec","Europe/Tallinn":"ee","Africa/Cairo":"eg","Africa/El_Aaiun":"eh","Africa/Asmara":"er","Europe/Madrid":"es","Africa/Ceuta":"es","Atlantic/Canary":"es","Africa/Addis_Ababa":"et","Europe/Helsinki":"fi","Pacific/Fiji":"fj","Atlantic/Stanley":"fk","Pacific/Chuuk":"fm","Pacific/Pohnpei":"fm","Pacific/Kosrae":"fm","Atlantic/Faroe":"fo","Europe/Paris":"fr","Africa/Libreville":"ga","Europe/London":"gb","America/Grenada":"gd","Asia/Tbilisi":"ge","America/Cayenne":"gf","Europe/Guernsey":"gg","Africa/Accra":"gh","Europe/Gibraltar":"gi","America/Nuuk":"gl","America/Danmarkshavn":"gl","America/Scoresbysund":"gl","America/Thule":"gl","Africa/Banjul":"gm","Africa/Conakry":"gn","America/Guadeloupe":"gp","Africa/Malabo":"gq","Europe/Athens":"gr","Atlantic/South_Georgia":"gs","America/Guatemala":"gt","Pacific/Guam":"gu","Africa/Bissau":"gw","America/Guyana":"gy","Asia/Hong_Kong":"hk","America/Tegucigalpa":"hn","Europe/Zagreb":"hr","America/Port-au-Prince":"ht","Europe/Budapest":"hu","Asia/Jakarta":"id","Asia/Pontianak":"id","Asia/Makassar":"id","Asia/Jayapura":"id","Europe/Dublin":"ie","Asia/Jerusalem":"il","Europe/Isle_of_Man":"im","Asia/Kolkata":"in","Indian/Chagos":"io","Asia/Baghdad":"iq","Asia/Tehran":"ir","Atlantic/Reykjavik":"is","Europe/Rome":"it","Europe/Jersey":"je","America/Jamaica":"jm","Asia/Amman":"jo","Asia/Tokyo":"jp","Africa/Nairobi":"ke","Asia/Bishkek":"kg","Asia/Phnom_Penh":"kh","Pacific/Tarawa":"ki","Pacific/Kanton":"ki","Pacific/Kiritimati":"ki","Indian/Comoro":"km","America/St_Kitts":"kn","Asia/Pyongyang":"kp","Asia/Seoul":"kr","Asia/Kuwait":"kw","America/Cayman":"ky","Asia/Almaty":"kz","Asia/Qyzylorda":"kz","Asia/Qostanay":"kz","Asia/Aqtobe":"kz","Asia/Aqtau":"kz","Asia/Atyrau":"kz","Asia/Oral":"kz","Asia/Vientiane":"la","Asia/Beirut":"lb","America/St_Lucia":"lc","Europe/Vaduz":"li","Asia/Colombo":"lk","Africa/Monrovia":"lr","Africa/Maseru":"ls","Europe/Vilnius":"lt","Europe/Luxembourg":"lu","Europe/Riga":"lv","Africa/Tripoli":"ly","Africa/Casablanca":"ma","Europe/Monaco":"mc","Europe/Chisinau":"md","Europe/Podgorica":"me","America/Marigot":"mf","Indian/Antananarivo":"mg","Pacific/Majuro":"mh","Pacific/Kwajalein":"mh","Europe/Skopje":"mk","Africa/Bamako":"ml","Asia/Yangon":"mm","Asia/Ulaanbaatar":"mn","Asia/Hovd":"mn","Asia/Macau":"mo","Pacific/Saipan":"mp","America/Martinique":"mq","Africa/Nouakchott":"mr","America/Montserrat":"ms","Europe/Malta":"mt","Indian/Mauritius":"mu","Indian/Maldives":"mv","Africa/Blantyre":"mw","America/Mexico_City":"mx","America/Cancun":"mx","America/Merida":"mx","America/Monterrey":"mx","America/Matamoros":"mx","America/Chihuahua":"mx","America/Ciudad_Juarez":"mx","America/Ojinaga":"mx","America/Mazatlan":"mx","America/Bahia_Banderas":"mx","America/Hermosillo":"mx","America/Tijuana":"mx","Asia/Kuala_Lumpur":"my","Asia/Kuching":"my","Africa/Maputo":"mz","Africa/Windhoek":"na","Pacific/Noumea":"nc","Africa/Niamey":"ne","Pacific/Norfolk":"nf","Africa/Lagos":"ng","America/Managua":"ni","Europe/Amsterdam":"nl","Europe/Oslo":"no","Asia/Kathmandu":"np","Pacific/Nauru":"nr","Pacific/Niue":"nu","Pacific/Auckland":"nz","Pacific/Chatham":"nz","Asia/Muscat":"om","America/Panama":"pa","America/Lima":"pe","Pacific/Tahiti":"pf","Pacific/Marquesas":"pf","Pacific/Gambier":"pf","Pacific/Port_Moresby":"pg","Pacific/Bougainville":"pg","Asia/Manila":"ph","Asia/Karachi":"pk","Europe/Warsaw":"pl","America/Miquelon":"pm","Pacific/Pitcairn":"pn","America/Puerto_Rico":"pr","Asia/Gaza":"ps","Asia/Hebron":"ps","Europe/Lisbon":"pt","Atlantic/Madeira":"pt","Atlantic/Azores":"pt","Pacific/Palau":"pw","America/Asuncion":"py","Asia/Qatar":"qa","Indian/Reunion":"re","Europe/Bucharest":"ro","Europe/Belgrade":"rs","Europe/Kaliningrad":"ru","Europe/Moscow":"ru","Europe/Simferopol":"ua","Europe/Kirov":"ru","Europe/Volgograd":"ru","Europe/Astrakhan":"ru","Europe/Saratov":"ru","Europe/Ulyanovsk":"ru","Europe/Samara":"ru","Asia/Yekaterinburg":"ru","Asia/Omsk":"ru","Asia/Novosibirsk":"ru","Asia/Barnaul":"ru","Asia/Tomsk":"ru","Asia/Novokuznetsk":"ru","Asia/Krasnoyarsk":"ru","Asia/Irkutsk":"ru","Asia/Chita":"ru","Asia/Yakutsk":"ru","Asia/Khandyga":"ru","Asia/Vladivostok":"ru","Asia/Ust-Nera":"ru","Asia/Magadan":"ru","Asia/Sakhalin":"ru","Asia/Srednekolymsk":"ru","Asia/Kamchatka":"ru","Asia/Anadyr":"ru","Africa/Kigali":"rw","Asia/Riyadh":"sa","Pacific/Guadalcanal":"sb","Indian/Mahe":"sc","Africa/Khartoum":"sd","Europe/Stockholm":"se","Asia/Singapore":"sg","Atlantic/St_Helena":"sh","Europe/Ljubljana":"si","Arctic/Longyearbyen":"sj","Europe/Bratislava":"sk","Africa/Freetown":"sl","Europe/San_Marino":"sm","Africa/Dakar":"sn","Africa/Mogadishu":"so","America/Paramaribo":"sr","Africa/Juba":"ss","Africa/Sao_Tome":"st","America/El_Salvador":"sv","America/Lower_Princes":"sx","Asia/Damascus":"sy","Africa/Mbabane":"sz","America/Grand_Turk":"tc","Africa/Ndjamena":"td","Indian/Kerguelen":"tf","Africa/Lome":"tg","Asia/Bangkok":"th","Asia/Dushanbe":"tj","Pacific/Fakaofo":"tk","Asia/Dili":"tl","Asia/Ashgabat":"tm","Africa/Tunis":"tn","Pacific/Tongatapu":"to","Europe/Istanbul":"tr","America/Port_of_Spain":"tt","Pacific/Funafuti":"tv","Asia/Taipei":"tw","Africa/Dar_es_Salaam":"tz","Europe/Kyiv":"ua","Africa/Kampala":"ug","Pacific/Midway":"um","Pacific/Wake":"um","America/New_York":"us","America/Detroit":"us","America/Kentucky/Louisville":"us","America/Kentucky/Monticello":"us","America/Indiana/Indianapolis":"us","America/Indiana/Vincennes":"us","America/Indiana/Winamac":"us","America/Indiana/Marengo":"us","America/Indiana/Petersburg":"us","America/Indiana/Vevay":"us","America/Chicago":"us","America/Indiana/Tell_City":"us","America/Indiana/Knox":"us","America/Menominee":"us","America/North_Dakota/Center":"us","America/North_Dakota/New_Salem":"us","America/North_Dakota/Beulah":"us","America/Denver":"us","America/Boise":"us","America/Phoenix":"us","America/Los_Angeles":"us","America/Anchorage":"us","America/Juneau":"us","America/Sitka":"us","America/Metlakatla":"us","America/Yakutat":"us","America/Nome":"us","America/Adak":"us","Pacific/Honolulu":"us","America/Montevideo":"uy","Asia/Samarkand":"uz","Asia/Tashkent":"uz","Europe/Vatican":"va","America/St_Vincent":"vc","America/Caracas":"ve","America/Tortola":"vg","America/St_Thomas":"vi","Asia/Ho_Chi_Minh":"vn","Pacific/Efate":"vu","Pacific/Wallis":"wf","Pacific/Apia":"ws","Asia/Aden":"ye","Indian/Mayotte":"yt","Africa/Johannesburg":"za","Africa/Lusaka":"zm","Africa/Harare":"zw","America/Indianapolis":"us","America/Fort_Wayne":"us","America/Louisville":"us","America/Montreal":"ca","America/Thunder_Bay":"ca","Australia/ACT":"au","Australia/NSW":"au","Australia/Victoria":"au","Asia/Calcutta":"in","Asia/Katmandu":"np","Europe/Kiev":"ua"};
  var key="eeAppleStorefront", pref="ee_storefront";
  function code(value){return /^[a-z]{2}$/i.test(String(value||""))?String(value).toLowerCase():"";}
  function supported(value){return Object.prototype.hasOwnProperty.call(markets,value);}
  function estimate(zone,languages){
    if(Object.prototype.hasOwnProperty.call(zones,zone))return zones[zone];
    for(var i=0;i<(languages||[]).length;i++){
      var region="";
      try{region=new Intl.Locale(languages[i]).region||"";}catch(e){
        var m=String(languages[i]).match(/[-_]([A-Za-z]{2})(?:-|$)/);region=m?m[1]:"";
      }
      if(code(region))return code(region);
    }
    return "";
  }
  function browserEstimate(){
    var zone="";
    try{zone=Intl.DateTimeFormat().resolvedOptions().timeZone||"";}catch(e){}
    return estimate(zone,root.navigator&&(root.navigator.languages||[root.navigator.language]));
  }
  function preference(){
    var v="";
    try{v=new URL(root.location.href).searchParams.get(pref)||"";}catch(e){}
    if(v==="auto"||supported(v))return v;
    try{v=root.localStorage.getItem(key)||"";}catch(e){}
    return supported(v)?v:"auto";
  }
  function selectPreference(value){
    if(value!=="auto"&&!supported(value))return;
    var u=new URL(root.location.href);
    try{
      if(value==="auto")root.localStorage.removeItem(key);else root.localStorage.setItem(key,value);
      u.searchParams.delete(pref);
    }catch(e){u.searchParams.set(pref,value);}
    root.location.assign(u.href);
  }
  async function choose(endpoint){
    var manual=preference();
    if(manual!=="auto")return {country:manual,source:"manual",preference:manual};
    if(endpoint){
      // Only a configured first-party/operator-controlled country endpoint.
      // No GPS, Apple login, external IP lookup or user identifiers.
      try{
        var response=await root.fetch(endpoint,{credentials:"omit",cache:"no-store",signal:AbortSignal.timeout(1200)});
        if(response.ok){
          var data=await response.json(), country=code(data.country);
          if(country)return {country:country,source:"network",preference:"auto"};
        }
      }catch(e){}
    }
    var detected=browserEstimate();
    return {country:detected||"fr",source:detected?"browser":"default",preference:"auto"};
  }
  function validOverlay(payload,country,postId){
    if(!payload||payload.storefrontVersion!==1||payload.storefront!==country.toUpperCase()||
       String(payload.postId)!==String(postId)||!Array.isArray(payload.categories))return false;
    if(!Number.isFinite(payload.generatedAt)||Date.now()/1000-payload.generatedAt>30*86400)return false;
    var has=false,valid=payload.categories.every(function(group){
      if(!group||!["LISTEN","WATCH","READ"].includes(group.category)||!Array.isArray(group.items))return false;
      return group.items.every(function(item){
        try{
          var u=new URL(item.url);
          var hosts=["geo.music.apple.com","music.apple.com","itunes.apple.com","tv.apple.com","books.apple.com"];
          if(u.protocol!=="https:"||!hosts.includes(u.hostname)||u.username||u.password||u.port||
             u.pathname.split("/")[1]!==country||u.searchParams.get("at")!=="1010lScn"||
             item.storefront!==country.toUpperCase())return false;
          if(["geo.music.apple.com","music.apple.com"].includes(u.hostname)&&u.searchParams.get("app")!=="music")return false;
          has=true;return true;
        }catch(e){return false;}
      });
    });
    return valid&&has;
  }
  var api={markets:markets,estimate:estimate,supported:supported,choose:choose,selectPreference:selectPreference,validOverlay:validOverlay};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.EEAppleStorefronts=api;
})(typeof window!=="undefined"?window:globalThis);
