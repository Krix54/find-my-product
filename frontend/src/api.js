window.FindBack = window.FindBack || {};

window.FindBack.CAMPUS_PLACES = [
  { name: "Main Library", lat: 37.4275, lng: -122.1697, x: 38, y: 34 },
  { name: "Student Union Cafe", lat: 37.4241, lng: -122.1704, x: 52, y: 68 },
  { name: "Engineering Hall", lat: 37.4282, lng: -122.1731, x: 20, y: 26 },
  { name: "Science Auditorium", lat: 37.4260, lng: -122.1715, x: 30, y: 52 },
  { name: "Campus Stadium Gate B", lat: 37.4345, lng: -122.1610, x: 78, y: 24 },
  { name: "Main Lost & Found Desk", lat: 37.4248, lng: -122.1699, x: 58, y: 56 }
];

window.FindBack.apiRequest = async function (path, options = {}, currentUser = null) {
  const headers = { ...(options.headers || {}) };
  if (!(options.body instanceof FormData)) {
    headers["Content-Type"] = headers["Content-Type"] || "application/json";
  }
  if (currentUser) {
    headers["X-User-Id"] = currentUser.id;
    headers["X-User-Role"] = currentUser.role;
  }
  const res = await fetch(path, { ...options, headers });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    throw new Error((data && data.detail) || `HTTP ${res.status}`);
  }
  return data;
};

window.FindBack.stateBadgeClass = function (state) {
  const map = {
    "Open": "badge-open",
    "Possible match": "badge-match",
    "Verifying": "badge-verifying",
    "Approved": "badge-approved",
    "Pickup scheduled": "badge-pickup",
    "Returned": "badge-returned",
    "Rejected": "badge-rejected",
    "Escalated": "badge-escalated"
  };
  return "badge " + (map[state] || "badge-open");
};
