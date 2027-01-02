(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.a4732d7b5a517459.js","sha256":"a4732d7b5a5174598a58226c2f1fd0882cd44ce2401279343f730a710910a10b","count":274});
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
