(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.f68b4a842b863d4f.js","sha256":"f68b4a842b863d4fd4bd99e9c934e73a039e5a78546c5071c9c960645282a241","count":244});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeGenreManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:genre-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:genre-data-error", {detail:{reason:"genre data unavailable"}}));
  };
  document.head.appendChild(script);
}());
