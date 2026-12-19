import encoding from "k6/encoding";
import http from "k6/http";
import { check } from "k6";

const BASE = __ENV.BASE || "http://api:8000";
const HEAVY = __ENV.HEAVY;
const PROFILE = __ENV.PROFILE || "mixed";
const RATE = Number(__ENV.RATE || 2);
const LIMIT = Number(__ENV.LIMIT_MS || 500);
const weights = [["list", 38], ["detail", 24], ["summary", 6], ["cover", 12], ["scan", 6], ["issue", 7], ["return", 7]];
const paths = {
  list: "/api/loans", detail: "/api/loans/1", summary: "/api/summary",
  cover: "/api/books/1/files/cover", scan: "/api/books/1/files/scan",
  issue: "/api/loans", return: "/api/loans/1/return",
};
export const options = {
  scenarios: {
    workload: {executor:"constant-arrival-rate",rate:RATE,timeUnit:"1s",
               duration:__ENV.DURATION || "30s",preAllocatedVUs:Math.max(RATE * 2,10),
               maxVUs:Math.max(RATE * 5,30)},
  },
  thresholds: {
    "http_req_duration{type:target}": ["p(95)<" + LIMIT],
    "http_req_failed{type:target}": ["rate<0.01"],
    dropped_iterations: ["count==0"],
  },
};
http.setResponseCallback(http.expectedStatuses(200, 201, 409));
export function setup() {
  if (PROFILE === "heavy" && !paths[HEAVY]) throw new Error("Specify a measured HEAVY operation");
  const authorization = "Basic "+encoding.b64encode("librarian:"+__ENV.LIBRARY_PASSWORD);
  const probe = http.get(BASE + paths.list, {headers:{Authorization:authorization},tags:{type:"setup"}});
  if (probe.status !== 200) throw new Error("Authentication check failed");
  return {authorization};
}
function weighted() {
  let draw = Math.random() * 100;
  for (const [op, weight] of weights) {
    draw -= weight;
    if (draw < 0) return op;
  }
}
export default function ({authorization}) {
  const op = PROFILE === "heavy" ? HEAVY : weighted();
  const headers = {Authorization:authorization, "Content-Type":"application/json"};
  const tags = {type:"target", operation:op};
  const write = op === "issue" || op === "return";
  const body = op === "issue" ? JSON.stringify({reader_id:1,copy_id:1}) : null;
  const response = http.request(write ? "POST" : "GET", BASE + paths[op], body, {headers,tags});
  check(response, {"expected response": r => op === "issue" ? [201,409].includes(r.status) : r.status === 200});
}

export function handleSummary(data) {
  return { stdout: JSON.stringify(data, null, 2) + "\n" };
}
