(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.b2cf194d71ddb27c.js","sha256":"b2cf194d71ddb27c34e24ecabaefd72eeac6e38e4ff8e8a99a97fce0f21332bd","count":275});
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
