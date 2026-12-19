(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.ad18be3aaa0fa544.js","sha256":"ad18be3aaa0fa54415495d22062cfa0c427c52c4fe3846a98f7bb5d4f2ea0203","count":2188,"publishedAt":"2026-12-19T19:08:51Z","state":"calendar-state.json","stateSha256":"d85475e53bb9ca07fa4ab096f7be9cf7e7e40f0ef84432c070818a1f1ee54921","sourceState":"calendar-source-state.json","sourceStateSha256":"a88db31c51b152aa7737a456a54f9e573b736b1f0ec2eccba10c0d9a84e330e7"});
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
