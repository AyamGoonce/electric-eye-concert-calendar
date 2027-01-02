(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.94ad1d732b230428.js","sha256":"94ad1d732b2304283ca8cb1914d76174dff4d9b3cb98753e7faa1e40ca2bc9ee","count":2153,"publishedAt":"2027-01-02T00:13:42Z","state":"calendar-state.json","stateSha256":"790083723a865cc4a25a07f91de7b3a35fd5245be0e1cd64ea873dc9c58b8190","sourceState":"calendar-source-state.json","sourceStateSha256":"ddda367ddbd06d06e8918a9b58f4ae5680802501cc84a3f88f7edcc3cef33848"});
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
