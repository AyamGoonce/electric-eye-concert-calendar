(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.62dcebd81d940133.js","sha256":"62dcebd81d940133132c7fc3f4abd67704e60838b0a9d0694e26b0df771c2615","count":2166,"publishedAt":"2026-12-21T21:07:57Z","state":"calendar-state.json","stateSha256":"661e3386169de014301af2834818606848fdd15ec531ca4b7565aafa54ba5f3f","sourceState":"calendar-source-state.json","sourceStateSha256":"13897947f34b9f7d3ca6c3578bb094c7b271faa5427535035b4f0e8f26b6e5c0"});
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
