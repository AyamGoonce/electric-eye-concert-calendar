(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.25e29ba9d2107eaf.js","sha256":"25e29ba9d2107eafc243a588deb386de44ba6394ef6d1121cec08e069634b798","count":2097,"publishedAt":"2026-11-28T17:44:31Z","state":"calendar-state.json","stateSha256":"f21750561df360ab2d975590696d26f80c959c3d2268b4e88af9f0197ec58197","sourceState":"calendar-source-state.json","sourceStateSha256":"d9757ce327251656cb7038e2dca78cc595c9a678af776394b003ee5137b8e144"});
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
