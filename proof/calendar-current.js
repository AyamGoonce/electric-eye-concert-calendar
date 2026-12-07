(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5855fd60e5655a8e.js","sha256":"5855fd60e5655a8ee4b48b9abb2c52965242955579b70cc5ce0392a84a884b56","count":2076,"publishedAt":"2026-12-07T08:58:13Z","state":"calendar-state.json","stateSha256":"ee60b92dc609b0ce897d05dccaea9f2a891c02f43635004692b0ed64c099b06f","sourceState":"calendar-source-state.json","sourceStateSha256":"9548f798343935952c24dbd912254e83a0f84e65f0863762cbf93b44a484a411"});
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
