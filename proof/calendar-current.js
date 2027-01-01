(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e141feb197ed5841.js","sha256":"e141feb197ed5841401a794ef844f9fa28379635b932c9c59a3b4f94a925228f","count":2156,"publishedAt":"2027-01-01T10:58:37Z","state":"calendar-state.json","stateSha256":"9edcc73ad595bba45aec83bc42fec1b29f261c7bf352c5611429761025844687","sourceState":"calendar-source-state.json","sourceStateSha256":"96050d1f00434558e9de4e427f04dc0cf7fecebaaf0263ee40b08585befae099"});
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
