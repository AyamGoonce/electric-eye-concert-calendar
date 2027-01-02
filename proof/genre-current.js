(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.e1a8bfbd97e88210.js","sha256":"e1a8bfbd97e88210e7df503afb042c2f3dd0a33730bdac37caed178195fab80b","count":274});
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
