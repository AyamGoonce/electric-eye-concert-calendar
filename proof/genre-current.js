(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.fcc181808d4819b5.js","sha256":"fcc181808d4819b5a83f044cb5b64ed9038fcc7bc72b431e4452eba81cc5da08","count":247});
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
