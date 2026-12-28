(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.98336aa674f5f403.js","sha256":"98336aa674f5f4032b73463b9ee317cf2a2b5ed12ac60ccc644a364c95aa0c9b","count":2165,"publishedAt":"2026-12-28T18:54:15Z","state":"calendar-state.json","stateSha256":"3ba1a2e985153d87dfbc0a316fc14a38c0f8c6e144ce2a5354566706d6fae99a","sourceState":"calendar-source-state.json","sourceStateSha256":"bc858f7e923f22d71047083defaf3072fc1ace9ef6a4c97e8a3583d0f42aa612"});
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
