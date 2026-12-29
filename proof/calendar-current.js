(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.97d0dcc9f01ca3b2.js","sha256":"97d0dcc9f01ca3b2184c295314a2ddd4c5de53d6a55fcb0c076ba8980d8f4852","count":2161,"publishedAt":"2026-12-29T17:23:46Z","state":"calendar-state.json","stateSha256":"ee6abac64a8542e99008ae3969585ea072eb3b4fd81b75cbd6d298197aacd534","sourceState":"calendar-source-state.json","sourceStateSha256":"2c8388abecfad32269e78d5d6abae0d8efdc09d31b68f51db6094dc1f3c7960b"});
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
