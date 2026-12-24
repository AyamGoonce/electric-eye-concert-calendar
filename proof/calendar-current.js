(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.963d7cae8c7e020a.js","sha256":"963d7cae8c7e020a7f61d7f3db88b0ece30f20fea401a79662585caa7e4ca57d","count":2176,"publishedAt":"2026-12-24T01:32:50Z","state":"calendar-state.json","stateSha256":"4edf9ca3d3c34fc4a29a846b051230848ccd80e64c08c93837cd86b2591653d5","sourceState":"calendar-source-state.json","sourceStateSha256":"ae1d40c11458563dbc48dc5f392454dcf069909b6750d354ff8b6076ebcbbbe2"});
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
