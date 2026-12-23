(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.85e517dac647920d.js","sha256":"85e517dac647920dbcf459fc5709a08697f3b662819756e6123c0d998d9c5b84","count":2171,"publishedAt":"2026-12-23T15:48:20Z","state":"calendar-state.json","stateSha256":"e533fabe728ad44561d03bc9ccd4357e2128c730ee76c8d88adf618b099dd3b9","sourceState":"calendar-source-state.json","sourceStateSha256":"0d279d84cba16225f0e0d932017aca52f38b806d5f8e71f8929c7a197a673f7a"});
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
