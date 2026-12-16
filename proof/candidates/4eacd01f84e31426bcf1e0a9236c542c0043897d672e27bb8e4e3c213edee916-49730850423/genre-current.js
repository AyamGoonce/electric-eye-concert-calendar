(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.13e521def3ce6067.js","sha256":"13e521def3ce60679e5e2b3b3167ba3a6fd48647dc30a18c930947c2f502cf67","count":249});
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
