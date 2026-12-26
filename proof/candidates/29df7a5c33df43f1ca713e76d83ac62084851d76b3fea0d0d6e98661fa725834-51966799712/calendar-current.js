(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.29df7a5c33df43f1.js","sha256":"29df7a5c33df43f1ca713e76d83ac62084851d76b3fea0d0d6e98661fa725834","count":2186,"publishedAt":"2026-12-26T15:18:29Z","state":"calendar-state.json","stateSha256":"0dd959c8d05cc4a9667468b20553bdfa63f398375f470a4133b07e184010439f","sourceState":"calendar-source-state.json","sourceStateSha256":"ade9bc8a5a42310c332c4e172154aa54a9567ad218e7f0d84a4f96db6a58fea4"});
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
