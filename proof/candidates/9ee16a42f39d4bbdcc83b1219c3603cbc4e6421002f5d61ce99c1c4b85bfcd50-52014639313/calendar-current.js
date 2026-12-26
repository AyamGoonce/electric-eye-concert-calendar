(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.9ee16a42f39d4bbd.js","sha256":"9ee16a42f39d4bbdcc83b1219c3603cbc4e6421002f5d61ce99c1c4b85bfcd50","count":2186,"publishedAt":"2026-12-26T22:00:37Z","state":"calendar-state.json","stateSha256":"5a869e191c058851b94722af1156795b64e14f6d50aaab4135d56b2c5796001f","sourceState":"calendar-source-state.json","sourceStateSha256":"1d9ae171e9b5a15017092b1278ddb86a3e065753a467fc7d5b5bae3c699c1c71"});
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
