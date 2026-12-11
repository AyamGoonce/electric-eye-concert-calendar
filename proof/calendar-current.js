(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.8ac7d52605b71675.js","sha256":"8ac7d52605b716755839c8b9d81558271c686a0b9cca3eb8fe8d4dc34dff674f","count":2174,"publishedAt":"2026-12-11T11:11:08Z","state":"calendar-state.json","stateSha256":"e4f6810a86b0050b8ea099b187d2c173de90564ac361cbcc2ace0706ccb59bb6","sourceState":"calendar-source-state.json","sourceStateSha256":"3f8b1cf5b588f9414933d2802601579e77ffc9131250ab1ca242b2e7cf570670"});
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
