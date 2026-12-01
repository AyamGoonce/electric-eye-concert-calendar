(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.c497afd3868a7eeb.js","sha256":"c497afd3868a7eebe0fe187d38bfe995404bcc6c18c94c5489e820dee978877f","count":244});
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
