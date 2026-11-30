(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.cadfe126f45283bd.js","sha256":"cadfe126f45283bdf2e6bab89c456e669ffd89726960f851835904722b2456e4","count":2079,"publishedAt":"2026-11-30T16:58:20Z","state":"calendar-state.json","stateSha256":"39e4cb3b9086b782f587f572d9f61c2e1e30dac9c6769dfc5400a789ab7885b0","sourceState":"calendar-source-state.json","sourceStateSha256":"5debebc033d9951188613a9580bb4ec4581f86098a7cb3a51ec9e7801821f99c"});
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
