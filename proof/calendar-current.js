(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a18f5f13d6664b92.js","sha256":"a18f5f13d6664b92f6e7d54c6860588373ff6ca4ee268fefc287656748d0a156","count":2169,"publishedAt":"2026-12-20T18:50:13Z","state":"calendar-state.json","stateSha256":"2ea5b5f17d94da6cbf83c677d8ac738f86eeb06168abf1f55bb39f044fe2efd2","sourceState":"calendar-source-state.json","sourceStateSha256":"370f8eac0edbcfb7d7bb828de9e4e6ae05ffd26204579645188455b1a76fffcb"});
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
