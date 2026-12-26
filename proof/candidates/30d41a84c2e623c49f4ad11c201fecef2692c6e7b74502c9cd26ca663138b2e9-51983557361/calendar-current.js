(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.30d41a84c2e623c4.js","sha256":"30d41a84c2e623c49f4ad11c201fecef2692c6e7b74502c9cd26ca663138b2e9","count":2185,"publishedAt":"2026-12-26T17:43:28Z","state":"calendar-state.json","stateSha256":"8ae4d8d626b1f9af68da8e1683e958d41dee22e6469567e49b566735f5f4dbb1","sourceState":"calendar-source-state.json","sourceStateSha256":"ff63b4588521ffc993af3c024f108df0c168ffb0e6f14986a8fa6d54374a7bee"});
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
