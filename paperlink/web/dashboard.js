// Dashboard polling and tag card reconciliation.
import { getStatus, getTags } from "./api.js";
import { createCard, updateCard } from "./tag-card.js";

const root = document.querySelector("#tags");
const status = document.querySelector("#status");
const cards = new Map();

async function refresh() {
  try {
    const radio = await getStatus();
    status.textContent = `${radio.radio} · ${radio.profile ?? ""} · Channel ${radio.channel}`;
    const tags = await getTags();
    const seen = new Set(tags.map((tag) => tag.mac));
    for (const [mac, card] of cards) {
      if (!seen.has(mac)) {
        card.remove();
        cards.delete(mac);
      }
    }
    for (const [index, tag] of tags.entries()) {
      if (!cards.has(tag.mac)) cards.set(tag.mac, createCard(tag));
      const card = cards.get(tag.mac);
      updateCard(card, tag);
      // Avoid moving existing cards during polling (including focused inputs).
      const current = root.children[index] ?? null;
      if (current !== card) root.insertBefore(card, current);
    }
  } catch (error) {
    status.textContent = error.message;
  } finally {
    setTimeout(refresh, 3000);
  }
}

refresh();
