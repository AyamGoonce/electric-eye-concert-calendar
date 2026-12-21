(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.4cba9385111c6f14.js","sha256":"4cba9385111c6f14ab34f69d03355ad09edb899de2ed106ef099334955f87614","count":2164,"publishedAt":"2026-12-21T10:47:11Z","state":"calendar-state.json","stateSha256":"e578a00ce86a1a57a12d1505b20e0d7bdfe58d05415940d1c550d4a1073e9212","sourceState":"calendar-source-state.json","sourceStateSha256":"7fa0068f4c9c920fac25a411cd697f84a1e5879b8fea660b7d8c07a75d51b11d"});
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
