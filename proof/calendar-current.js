(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.64fc92a1ccfa61c1.js","sha256":"64fc92a1ccfa61c158bee48addff7f248917972af8b99861ca6966f4fb825f32","count":2187,"publishedAt":"2026-12-19T05:03:50Z","state":"calendar-state.json","stateSha256":"798471c9a00c6e357adf78e9c5438128875b42f0dcb684aa26c8b82c6439a9bb","sourceState":"calendar-source-state.json","sourceStateSha256":"1dd1171f10ce29a128081125f8ea1b7a14a1b6b62447c5ac4ed3baf740aaed36"});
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
