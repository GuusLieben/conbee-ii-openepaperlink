// All HTTP calls used by the dashboard.
async function request(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || `HTTP ${response.status}`);
  }
  return response.json();
}

export function getStatus() {
  return request("/api/status");
}

export function getTags() {
  return request("/api/tags");
}

export function tagPath(mac, suffix) {
  return `/api/tags/${encodeURIComponent(mac)}/${suffix}`;
}

export function saveSettings(mac, form) {
  return request(tagPath(mac, "settings"), {
    method: "POST",
    body: new FormData(form),
  });
}

export function queueImage(mac, form) {
  const fields = form.elements;
  const body = new FormData();
  body.append("file", fields.file.files[0]);
  const query = new URLSearchParams({ color: fields.color.checked });
  if (fields.width.value && fields.height.value) {
    query.set("width", fields.width.value);
    query.set("height", fields.height.value);
    query.set("rotation", fields.rotation.value);
  }
  return request(`${tagPath(mac, "image")}?${query}`, { method: "POST", body });
}
