(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.509875d54452078f.js","sha256":"509875d54452078f8451512738188a9a84adfca737982c10229d867db450d6b3","count":2204,"publishedAt":"2026-12-18T15:44:33Z","state":"calendar-state.json","stateSha256":"b5549a551c0001532e499d2038af40b694b43cade06949e94609e49106e1744e","sourceState":"calendar-source-state.json","sourceStateSha256":"ff800ecb54d4b054da8a0fafe0342a9f6fc24f4f7d4fdde0bf46dbafe9093e16"});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeConcertManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:concert-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:concert-data-error", {detail:{reason:"data asset unavailable"}}));
  };
  document.head.appendChild(script);
}());
