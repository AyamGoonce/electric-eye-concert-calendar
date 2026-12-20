(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.ad684717341a5620.js","sha256":"ad684717341a5620c3f15aa2e36a7f4bed858f46ada852a4cbf7408eb8690b96","count":168});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeVenueManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:venue-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:venue-data-error", {detail:{reason:"venue data unavailable"}}));
  };
  document.head.appendChild(script);
}());
