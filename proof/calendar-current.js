(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.d539936f7732c050.js","sha256":"d539936f7732c050b967ae29bf83eea3b280dd13cff88fefe0a9e69c2e271231","count":2164,"publishedAt":"2026-12-31T12:11:37Z","state":"calendar-state.json","stateSha256":"98423f2285641e3412b0552693cde326cc172d3477bbb3e4d9ae9fccf0287f9e","sourceState":"calendar-source-state.json","sourceStateSha256":"8e2086a05367166a3f8accbcddec3f2fa5534df201e0d42081229d33590c7047"});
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
