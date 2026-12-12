(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.497fd13c43e6c6bb.js","sha256":"497fd13c43e6c6bb56634a2941124ed81db0b2417d4ef10b3af63f617018fe13","count":2155,"publishedAt":"2026-12-12T14:53:54Z","state":"calendar-state.json","stateSha256":"f0302caf03afd49ade65670061a0ea092b0f494ad13cc9dc9d1dfd291e87ccf3","sourceState":"calendar-source-state.json","sourceStateSha256":"12beaf04fe74a2298f0dd271c014194268e328ae44ba826713b6e0035036e16d"});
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
