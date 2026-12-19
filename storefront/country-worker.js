/* Optional first-party Cloudflare Worker. Do not deploy until the operator
 * owns/configures the endpoint. Country is derived from the connection at the
 * edge; no IP address is returned, stored or sent to external APIs. */
export default {
  async fetch(request) {
    const allowed = new Set(["https://www.electriceyerock.com","https://electriceyerock.com"]);
    const origin = request.headers.get("Origin");
    const headers = {"Content-Type":"application/json; charset=utf-8","Cache-Control":"private, no-store","Vary":"Origin"};
    if (allowed.has(origin)) headers["Access-Control-Allow-Origin"]=origin;
    if (request.method !== "GET") return new Response(null,{status:405,headers});
    if (origin && !allowed.has(origin)) return new Response(null,{status:403,headers});
    const country = String(request.cf?.country || "").toUpperCase();
    return new Response(JSON.stringify({country: /^[A-Z]{2}$/.test(country) && country!=="XX" && country!=="T1"?country:null}),{headers});
  }
};
