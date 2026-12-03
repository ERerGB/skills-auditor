import { Container } from "@cloudflare/containers";
import { createRemoteJWKSet, jwtVerify } from "jose";

export class Desktop extends Container {
  defaultPort = 6080;
  sleepAfter = "15m";
}

let keys;
export default {
  async fetch(request, env) {
    const issuer = env.ACCESS_ISSUER;
    const token = request.headers.get("Cf-Access-Jwt-Assertion");
    if (!token || !env.ACCESS_EMAIL || !env.ACCESS_AUD ||
        !/^https:\/\/[a-z0-9-]+\.cloudflareaccess\.com$/.test(issuer)) {
      return new Response("Access required", { status: 403 });
    }
    if (keys?.issuer !== issuer) {
      keys = { issuer, set: createRemoteJWKSet(new URL("/cdn-cgi/access/certs", issuer)) };
    }
    try {
      const { payload } = await jwtVerify(token, keys.set, {
        issuer, audience: env.ACCESS_AUD, algorithms: ["RS256"], requiredClaims: ["exp", "email"]
      });
      if (payload.email !== env.ACCESS_EMAIL) throw new Error("Identity mismatch");
    } catch {
      return new Response("Access denied", { status: 403 });
    }
    const url = new URL(request.url);
    if (request.method !== "GET") return new Response(null, { status: 405 });
    if (url.pathname === "/") {
      return Response.redirect(new URL("/vnc.html?autoconnect=1&resize=scale", url), 302);
    }
    const headers = new Headers();
    if (request.headers.get("Upgrade")?.toLowerCase() === "websocket") {
      if (request.headers.get("Origin") !== url.origin || url.pathname !== "/websockify") {
        return new Response(null, { status: 403 });
      }
      headers.set("Upgrade", "websocket");
      const protocol = request.headers.get("Sec-WebSocket-Protocol");
      if (protocol) headers.set("Sec-WebSocket-Protocol", protocol);
    }
    return env.DESKTOP.getByName("audit").fetch(new Request(url, { headers }));
  }
};
