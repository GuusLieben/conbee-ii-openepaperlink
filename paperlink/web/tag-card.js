// Create and refresh an individual tag card without discarding edited forms.
import { queueImage, saveSettings, tagPath } from "./api.js";

const template = document.querySelector("#tag-template");

function bindForm(form, action) {
  const message = form.querySelector("small");
  const button = form.querySelector("button");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    button.disabled = true;
    try {
      message.textContent = await action();
    } catch (error) {
      message.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
}

export function createCard(tag) {
  const card = template.content.firstElementChild.cloneNode(true);
  const settings = card.querySelector(".settings");
  settings.elements.alias.value = tag.alias;
  settings.elements.interval.value = tag.interval;
  bindForm(settings, async () => {
    await saveSettings(tag.mac, settings);
    return "Saved";
  });

  const upload = card.querySelector(".image-upload");
  bindForm(upload, async () => {
    const result = await queueImage(tag.mac, upload);
    // Refresh previews even if the previous image was also pending.
    delete card.dataset.preview;
    return JSON.stringify(result);
  });
  return card;
}

function refreshPreviews(card, tag) {
  const key = JSON.stringify([tag.image_state, tag.progress]);
  if (card.dataset.preview === key) return;
  card.dataset.preview = key;
  const panel = card.querySelector(".previews");
  panel.replaceChildren();
  for (const state of ["current", "pending"]) {
    const image = document.createElement("img");
    image.alt = `${state} image`;
    image.onerror = () => image.remove();
    image.src = `${tagPath(tag.mac, `preview/${state}`)}?v=${Date.now()}`;
    panel.append(image);
  }
}

export function updateCard(card, tag) {
  card.querySelector("h2").textContent = tag.alias || tag.mac;
  const hardware = tag.hw === null ? "unknown" : `0x${tag.hw.toString(16)}`;
  const detail = [
    `Hardware ${hardware}`,
    `${tag.battery ?? "?"} mV`,
    `${tag.temperature ?? "?"} °C`,
    `${tag.rssi} dBm`,
    tag.image_state ?? "idle",
  ];
  if (tag.progress) detail.push(`Block ${tag.progress.block}/${tag.progress.total}`);
  detail.push(`Last seen ${new Date(tag.last_seen * 1000).toLocaleTimeString()}`);
  card.querySelector(".info").textContent = detail.join(" · ");
  refreshPreviews(card, tag);
}
