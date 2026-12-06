(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.458962fc2b2f9438.js","sha256":"458962fc2b2f9438f230beb3c4db7f5fe872ccbca14eb6abb2c71de19b54053b","count":2092,"publishedAt":"2026-12-06T07:44:03Z","state":"calendar-state.json","stateSha256":"6c7fcdf299100196c717b45819319393eea46a36047444c059c2b13e7e35ad62","sourceState":"calendar-source-state.json","sourceStateSha256":"bac781d382982b8a9fac75b48cc866c5db31eb0b40e46294fe1c895eda3edce3"});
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
