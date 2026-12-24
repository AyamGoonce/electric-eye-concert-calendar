(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.cec124c3ca125060.js","sha256":"cec124c3ca1250608af7a653080fdedbd2913aeb64aaeab19e47c6ca0800f145","count":275});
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
