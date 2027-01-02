(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.d39d9f8ba362f8e3.js","sha256":"d39d9f8ba362f8e3fbb0b800757e5221809303c26a447897046d2ca161372f02","count":2153,"publishedAt":"2027-01-02T06:38:20Z","state":"calendar-state.json","stateSha256":"eec43f5d2f9fa83bfc10ba43e9db976bf1f0e379ddc1f6cfa064e74fc337a7d2","sourceState":"calendar-source-state.json","sourceStateSha256":"4971801054642fe995f5182d687e035481730119649cbfe3bdabd7d0a284614f"});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeConcertManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:concert-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:concert-data-error", {detail:{reason:"data asset unavailable"}}));
  };
  document.head.appendChild(script);
}());
