(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.40acd42f2ae4dfae.js","sha256":"40acd42f2ae4dfae89be0fee0f9452473d49b37bf58aec549881cfca6fa2573f","count":275});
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
