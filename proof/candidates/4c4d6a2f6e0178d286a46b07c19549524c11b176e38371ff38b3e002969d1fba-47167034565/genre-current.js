(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.4db210abda9b5870.js","sha256":"4db210abda9b5870a810ea7ea06237bf781dc0f2857b9555e3ccd2ab666d069d","count":249});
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
